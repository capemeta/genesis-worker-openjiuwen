"""Unit tests for jiuwenswarm.genesis_skills (S-1 / S-2 / S-3 & Fail-Closed)."""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
import zipfile

import pytest

from jiuwenswarm.genesis_auth.config import GenesisAuthConfig
from jiuwenswarm.genesis_auth.store import GenesisSessionRecord, GenesisSessionStore, GenesisUserProfile
from jiuwenswarm.genesis_skills.admission import (
    clear_genesis_skills_admission,
    get_genesis_blocked_skill_names,
    get_installed_genesis_status,
    reconcile_genesis_skills_for_turn,
    verify_installed_skills_sync,
)
from jiuwenswarm.genesis_skills.installer import (
    fork_genesis_skill_to_local,
    install_or_upgrade_genesis_skill,
    recover_interrupted_transactions,
    validate_genesis_package_content,
)
from jiuwenswarm.genesis_skills.models import GenesisSkillError, GenesisSkillManifest
from jiuwenswarm.genesis_skills.provenance import (
    is_genesis_managed_skill,
    read_genesis_provenance,
)
from jiuwenswarm.server.runtime.skill.skill_manager import (
    CATEGORY_UNKNOWN,
    normalize_sync_category,
)
from jiuwenswarm.server.runtime.skill.skilldev.state_utils import load_execution_disabled_skills


def _make_skill_zip(files: dict[str, bytes]) -> tuple[bytes, str]:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel, content in sorted(files.items()):
            zf.writestr(rel, content)
    raw = buf.getvalue()
    return raw, hashlib.sha256(raw).hexdigest()


def _valid_skill_md(name: str = "bid-review", desc: str = "Review tender documents.") -> bytes:
    return f"---\nname: {name}\ndescription: {desc}\n---\n\n# {name}\n\nFollow rules.\n".encode("utf-8")


def _make_session(
    *,
    sub: str = "user-1",
    tenant_id: str = "org-1",
    tenant_name: str = "Acme Corp",
    issuer: str = "http://127.0.0.1:9100/genesis-auth",
    gen: str = "gen-1",
) -> GenesisSessionRecord:
    return GenesisSessionRecord(
        issuer=issuer,
        client_id="genesis-workpal-native",
        access_token="tok-1",
        refresh_token="ref-1",
        expires_at=9999999999.0,
        obtained_at=1000.0,
        auth_session_id="sid-1",
        user=GenesisUserProfile(sub=sub, tenant_id=tenant_id, tenant_name=tenant_name),
        login_generation=gen,
    )


class _FakeAuthService:
    def __init__(self, store: GenesisSessionStore, platform_base_url: str = "http://127.0.0.1:8200") -> None:
        self._store = store
        self._cfg = GenesisAuthConfig(
            auth_issuer="http://127.0.0.1:9100/genesis-auth",
            platform_base_url=platform_base_url,
        )

    def get_config(self) -> GenesisAuthConfig:
        return self._cfg

    def get_valid_session(self) -> GenesisSessionRecord:
        rec = self._store.load()
        assert rec is not None
        return rec


class _FakeSkillClient:
    def __init__(
        self,
        *,
        manifest: GenesisSkillManifest,
        bundle_bytes: bytes,
        session: GenesisSessionRecord,
        platform_base_url: str = "http://127.0.0.1:8200",
        verify_handler: Any = None,
        header_sha: str | None = None,
    ) -> None:
        self.manifest = manifest
        self.bundle_bytes = bundle_bytes
        self.session = session
        self.platform_base_url = platform_base_url
        self.verify_handler = verify_handler
        self.header_sha = header_sha
        self.download_calls = 0
        self.verify_calls: list[list[dict[str, str]]] = []

    def fetch_manifest(self, resource_id: str, version_id: str) -> tuple[GenesisSkillManifest, str, GenesisSessionRecord]:
        return self.manifest, self.platform_base_url, self.session

    def download_bundle(
        self,
        resource_id: str,
        version_id: str,
        *,
        bundle_path: str = "",
        max_bytes: int = 32 * 1024 * 1024,
    ) -> tuple[bytes, str]:
        self.download_calls += 1
        sha = self.header_sha if self.header_sha is not None else hashlib.sha256(self.bundle_bytes).hexdigest()
        return self.bundle_bytes, sha

    def verify_batch(self, items: list[dict[str, str]], *, timeout_seconds: float = 4.0) -> dict[str, Any]:
        self.verify_calls.append(items)
        if self.verify_handler is not None:
            return self.verify_handler(items)
        return {
            "schema_version": "1.0",
            "org_id": self.session.user.tenant_id,
            "verified_at": "2026-12-03T03:00:00Z",
            "results": [
                {
                    "resource_id": item["resource_id"],
                    "version_id": item["version_id"],
                    "allowed": True,
                    "reason_code": None,
                    "availability_status": "active",
                    "latest_version": None,
                }
                for item in items
            ],
        }


def _setup_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> tuple[Path, GenesisSessionStore, _FakeAuthService]:
    monkeypatch.setenv("JIUWENSWARM_DATA_DIR", str(tmp_path))
    skills_dir = tmp_path / "profile" / "agent" / "skills"
    skills_dir.mkdir(parents=True, exist_ok=True)
    store = GenesisSessionStore()
    auth = _FakeAuthService(store)
    return skills_dir, store, auth


def test_install_reuse_upgrade_and_checksum_tamper(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    skills_dir, store, auth = _setup_env(monkeypatch, tmp_path)
    session = _make_session()
    store.save(session)

    raw_v1, sha_v1 = _make_skill_zip({"SKILL.md": _valid_skill_md("bid-review", "v1")})
    manifest_v1 = GenesisSkillManifest(
        org_id="org-1",
        org_name="Acme Corp",
        resource_id="res-1",
        catalog_key="bid-review",
        name="标书自检",
        version_id="ver-1",
        version_number=1,
        version_label="1.0.0",
        checksum_sha256=sha_v1,
        size_bytes=len(raw_v1),
        content_kind="prompt_template",
    )

    # 1. Tampered ZIP bytes must be rejected before touching skills_dir.
    tampered_client = _FakeSkillClient(
        manifest=manifest_v1,
        bundle_bytes=raw_v1 + b"tampered",
        session=session,
    )
    with pytest.raises(GenesisSkillError) as exc_info:
        install_or_upgrade_genesis_skill("res-1", "ver-1", skills_dir=skills_dir, skill_client=tampered_client)
    assert exc_info.value.code == "CHECKSUM_MISMATCH"
    assert not (skills_dir / "bid-review").exists()

    # 2. Valid install lands read-only provenance & stays pending_verify (blocked until S-3!).
    client_v1 = _FakeSkillClient(manifest=manifest_v1, bundle_bytes=raw_v1, session=session)
    res = install_or_upgrade_genesis_skill("res-1", "ver-1", skills_dir=skills_dir, skill_client=client_v1)
    assert res["action"] == "installed"
    assert client_v1.download_calls == 1
    assert is_genesis_managed_skill(skills_dir / "bid-review")
    prov = read_genesis_provenance(skills_dir / "bid-review")
    assert prov is not None and prov.version_id == "ver-1" and prov.artifact_sha256 == sha_v1
    # Never pre-approved before S-3!
    assert "bid-review" in get_genesis_blocked_skill_names(skills_dir, session_store=store)
    status_before = get_installed_genesis_status(skills_dir, auth_service=auth)
    assert status_before["skills"]["bid-review"]["status"] == "pending_verify"

    # 3. Repeat install of exact same version converges without re-downloading ZIP.
    res_reuse = install_or_upgrade_genesis_skill("res-1", "ver-1", skills_dir=skills_dir, skill_client=client_v1)
    assert res_reuse["action"] == "reused"
    assert client_v1.download_calls == 1

    # 4. Upgrade to v2 replaces files atomically.
    raw_v2, sha_v2 = _make_skill_zip({"SKILL.md": _valid_skill_md("bid-review", "v2")})
    manifest_v2 = GenesisSkillManifest(
        org_id="org-1",
        org_name="Acme Corp",
        resource_id="res-1",
        catalog_key="bid-review",
        name="标书自检",
        version_id="ver-2",
        version_number=2,
        version_label="1.1.0",
        checksum_sha256=sha_v2,
        size_bytes=len(raw_v2),
        content_kind="prompt_template",
    )
    client_v2 = _FakeSkillClient(manifest=manifest_v2, bundle_bytes=raw_v2, session=session)
    res_up = install_or_upgrade_genesis_skill("res-1", "ver-2", skills_dir=skills_dir, skill_client=client_v2)
    assert res_up["action"] == "upgraded"
    prov2 = read_genesis_provenance(skills_dir / "bid-review")
    assert prov2 is not None and prov2.version_id == "ver-2" and prov2.version_label == "1.1.0"


def test_conflicts_and_fork_to_local(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    skills_dir, store, _ = _setup_env(monkeypatch, tmp_path)
    session = _make_session()
    store.save(session)

    # Pre-existing personal skill blocks overwrite.
    personal_dir = skills_dir / "my-skill"
    personal_dir.mkdir()
    (personal_dir / "SKILL.md").write_bytes(_valid_skill_md("my-skill", "personal"))

    raw, sha = _make_skill_zip({"SKILL.md": _valid_skill_md("my-skill", "org")})
    manifest = GenesisSkillManifest(
        org_id="org-1",
        org_name="Acme Corp",
        resource_id="res-personal-conflict",
        catalog_key="my-skill",
        name="冲突技能",
        version_id="ver-1",
        version_number=1,
        version_label="1.0.0",
        checksum_sha256=sha,
        size_bytes=len(raw),
        content_kind="prompt_template",
    )
    client = _FakeSkillClient(manifest=manifest, bundle_bytes=raw, session=session)
    with pytest.raises(GenesisSkillError) as exc_info:
        install_or_upgrade_genesis_skill("res-personal-conflict", "ver-1", skills_dir=skills_dir, skill_client=client)
    assert exc_info.value.code == "SKILL_NAME_CONFLICT"
    assert client.download_calls == 0

    # Install clean org skill then check foreign-org conflict & fork-to-local.
    raw_org, sha_org = _make_skill_zip({"SKILL.md": _valid_skill_md("org-guide", "org guide")})
    manifest_org = GenesisSkillManifest(
        org_id="org-1",
        org_name="Org One",
        resource_id="res-org-1",
        catalog_key="org-guide",
        name="组织规范",
        version_id="ver-1",
        version_number=1,
        version_label="1.0.0",
        checksum_sha256=sha_org,
        size_bytes=len(raw_org),
        content_kind="prompt_template",
    )
    client_org1 = _FakeSkillClient(manifest=manifest_org, bundle_bytes=raw_org, session=session)
    install_or_upgrade_genesis_skill("res-org-1", "ver-1", skills_dir=skills_dir, skill_client=client_org1)

    # Foreign org with same catalog_key -> SKILL_ORG_CONFLICT.
    session_org2 = _make_session(sub="user-2", tenant_id="org-2", tenant_name="Org Two", gen="gen-2")
    store.save(session_org2)
    manifest_org2 = GenesisSkillManifest(
        org_id="org-2",
        org_name="Org Two",
        resource_id="res-org-2",
        catalog_key="org-guide",
        name="组织规范2",
        version_id="ver-2",
        version_number=1,
        version_label="1.0.0",
        checksum_sha256=sha_org,
        size_bytes=len(raw_org),
        content_kind="prompt_template",
    )
    client_org2 = _FakeSkillClient(manifest=manifest_org2, bundle_bytes=raw_org, session=session_org2)
    with pytest.raises(GenesisSkillError) as exc_org:
        install_or_upgrade_genesis_skill("res-org-2", "ver-2", skills_dir=skills_dir, skill_client=client_org2)
    assert exc_org.value.code == "SKILL_ORG_CONFLICT"

    # Default enterprise governance blocks fork-to-local (prevents bypassing anti-exfiltration / S-3).
    with pytest.raises(GenesisSkillError) as exc_fork:
        fork_genesis_skill_to_local("org-guide", "my-custom-guide", skills_dir=skills_dir)
    assert exc_fork.value.code == "SKILL_GENESIS_FORK_DISABLED"
    assert exc_fork.value.http_status == 403
    assert not (skills_dir / "my-custom-guide").exists()

    # Only when explicitly enabled by policy (allow_fork=True) does fork-to-local create a standalone copy.
    forked = fork_genesis_skill_to_local("org-guide", "my-custom-guide", skills_dir=skills_dir, allow_fork=True)
    assert forked["success"] is True
    assert not is_genesis_managed_skill(skills_dir / "my-custom-guide")
    assert "name: my-custom-guide" in (skills_dir / "my-custom-guide" / "SKILL.md").read_text(encoding="utf-8")


def test_defense_in_depth_rejects_scripts_and_macros(tmp_path: Path) -> None:
    # Reject .py file
    py_dir = tmp_path / "py-skill"
    py_dir.mkdir()
    (py_dir / "SKILL.md").write_bytes(_valid_skill_md("py-skill"))
    (py_dir / "run.py").write_text("print(1)\n", encoding="utf-8")
    with pytest.raises(GenesisSkillError) as exc_py:
        validate_genesis_package_content(py_dir, "py-skill")
    assert exc_py.value.code == "SKILL_CONTENT_UNSUPPORTED"

    # Reject Office macro docx
    docx_dir = tmp_path / "macro-skill"
    docx_dir.mkdir()
    (docx_dir / "SKILL.md").write_bytes(_valid_skill_md("macro-skill"))
    macro_buf = io.BytesIO()
    with zipfile.ZipFile(macro_buf, "w") as zf:
        zf.writestr("word/vbaProject.bin", b"macro")
    (docx_dir / "tpl.docx").write_bytes(macro_buf.getvalue())
    with pytest.raises(GenesisSkillError) as exc_macro:
        validate_genesis_package_content(docx_dir, "macro-skill")
    assert exc_macro.value.code == "SKILL_CONTENT_UNSUPPORTED"


def test_s3_admission_fail_closed_and_personal_isolation(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    skills_dir, store, auth = _setup_env(monkeypatch, tmp_path)
    session = _make_session()
    store.save(session)

    # Personal skill coexists in same skills_dir.
    personal = skills_dir / "personal-note"
    personal.mkdir()
    (personal / "SKILL.md").write_bytes(_valid_skill_md("personal-note", "local"))

    # Zero Genesis skills -> zero network.
    res_empty = verify_installed_skills_sync(skills_dir, auth_service=auth)
    assert res_empty.checked_count == 0
    assert load_execution_disabled_skills(skills_dir=skills_dir) == []

    # Install one Genesis skill.
    raw, sha = _make_skill_zip({"SKILL.md": _valid_skill_md("corp-skill", "corp")})
    manifest = GenesisSkillManifest(
        org_id="org-1",
        org_name="Acme Corp",
        resource_id="res-corp",
        catalog_key="corp-skill",
        name="企业技能",
        version_id="ver-1",
        version_number=1,
        version_label="1.0.0",
        checksum_sha256=sha,
        size_bytes=len(raw),
        content_kind="prompt_template",
    )
    client = _FakeSkillClient(manifest=manifest, bundle_bytes=raw, session=session)
    install_or_upgrade_genesis_skill("res-corp", "ver-1", skills_dir=skills_dir, skill_client=client)

    # Online verify allowed -> unblocked in load_execution_disabled_skills.
    rec_ok = verify_installed_skills_sync(skills_dir, auth_service=auth, skill_client=client)
    assert rec_ok.allowed_skills == ["corp-skill"]
    assert "corp-skill" not in load_execution_disabled_skills(skills_dir=skills_dir)
    assert "personal-note" not in load_execution_disabled_skills(skills_dir=skills_dir)

    # Offline/network error -> Fail-Closed for corp-skill, personal-note still usable!
    def _raise_offline(_items: list[dict[str, str]]) -> dict[str, Any]:
        raise GenesisSkillError("PLATFORM_UNREACHABLE", "offline", http_status=503)

    offline_client = _FakeSkillClient(manifest=manifest, bundle_bytes=raw, session=session, verify_handler=_raise_offline)
    rec_off = verify_installed_skills_sync(skills_dir, auth_service=auth, skill_client=offline_client)
    assert rec_off.blocked_skills == {"corp-skill": "OFFLINE_UNVERIFIED"}
    disabled = load_execution_disabled_skills(skills_dir=skills_dir)
    assert "corp-skill" in disabled
    assert "personal-note" not in disabled

    # Revoked version -> blocked with VERSION_REVOKED.
    def _revoked(items: list[dict[str, str]]) -> dict[str, Any]:
        return {
            "org_id": "org-1",
            "results": [
                {
                    "resource_id": items[0]["resource_id"],
                    "version_id": items[0]["version_id"],
                    "allowed": False,
                    "reason_code": "VERSION_REVOKED",
                    "availability_status": "revoked",
                }
            ],
        }

    revoked_client = _FakeSkillClient(manifest=manifest, bundle_bytes=raw, session=session, verify_handler=_revoked)
    rec_rev = verify_installed_skills_sync(skills_dir, auth_service=auth, skill_client=revoked_client)
    assert rec_rev.blocked_skills == {"corp-skill": "VERSION_REVOKED"}

    # Re-verify ok, then tamper local SKILL.md -> blocked locally without even hitting Platform!
    verify_installed_skills_sync(skills_dir, auth_service=auth, skill_client=client)
    assert "corp-skill" not in load_execution_disabled_skills(skills_dir=skills_dir)
    (skills_dir / "corp-skill" / "SKILL.md").write_text("tampered", encoding="utf-8")
    tamper_client = _FakeSkillClient(manifest=manifest, bundle_bytes=raw, session=session)
    rec_tamper = verify_installed_skills_sync(skills_dir, auth_service=auth, skill_client=tamper_client)
    assert rec_tamper.blocked_skills == {"corp-skill": "LOCAL_TAMPERED"}
    assert len(tamper_client.verify_calls) == 0

    # Logout clears session -> immediately blocked even without running verify!
    store.clear()
    clear_genesis_skills_admission()
    assert "corp-skill" in load_execution_disabled_skills(skills_dir=skills_dir)
    assert "personal-note" not in load_execution_disabled_skills(skills_dir=skills_dir)


def test_crash_recovery_restores_backup_and_sync_category(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    skills_dir, _, _ = _setup_env(monkeypatch, tmp_path)
    tx_dir = skills_dir / ".skillpack" / "genesis-tx" / "tx-crash-1"
    backup = tx_dir / "backup"
    backup.mkdir(parents=True)
    (backup / "SKILL.md").write_bytes(_valid_skill_md("recovered-skill", "restored"))
    (tx_dir / "journal.json").write_text(
        json.dumps({"state": "committing", "local_name": "recovered-skill", "state_existed": False}),
        encoding="utf-8",
    )

    recover_interrupted_transactions(skills_dir)
    assert (skills_dir / "recovered-skill" / "SKILL.md").is_file()
    assert not tx_dir.exists()
    assert normalize_sync_category("genesis-platform") == CATEGORY_UNKNOWN


def test_async_singleflight_reconcile(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    skills_dir, store, auth = _setup_env(monkeypatch, tmp_path)
    session = _make_session()
    store.save(session)

    raw, sha = _make_skill_zip({"SKILL.md": _valid_skill_md("sf-skill", "sf")})
    manifest = GenesisSkillManifest(
        org_id="org-1",
        org_name="Acme Corp",
        resource_id="res-sf",
        catalog_key="sf-skill",
        name="并发复核",
        version_id="ver-1",
        version_number=1,
        version_label="1.0.0",
        checksum_sha256=sha,
        size_bytes=len(raw),
        content_kind="prompt_template",
    )
    client = _FakeSkillClient(manifest=manifest, bundle_bytes=raw, session=session)
    install_or_upgrade_genesis_skill("res-sf", "ver-1", skills_dir=skills_dir, skill_client=client)

    async def _run() -> list[Any]:
        return await asyncio.gather(
            reconcile_genesis_skills_for_turn(skills_dir, auth_service=auth, skill_client=client),
            reconcile_genesis_skills_for_turn(skills_dir, auth_service=auth, skill_client=client),
        )

    results = asyncio.run(_run())
    assert all(r.allowed_skills == ["sf-skill"] for r in results)
    assert len(client.verify_calls) == 1


def test_router_rejects_non_uuid_and_rollback_preserves_old_version(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from urllib.parse import urlparse
    from jiuwenswarm.genesis_skills import installer as installer_mod
    from jiuwenswarm.genesis_skills.router import dispatch_genesis_skills_request

    skills_dir, store, _ = _setup_env(monkeypatch, tmp_path)
    session = _make_session()
    store.save(session)

    # 1. Router must reject non-UUID resource_id / version_id to prevent outbound path injection.
    class _MockHandler:
        def __init__(self, command: str, body: bytes = b"") -> None:
            self.command = command
            self.headers = {"Content-Length": str(len(body))}
            self.rfile = io.BytesIO(body)
            self.wfile = io.BytesIO()
            self.status = 0

        def send_response(self, status: int) -> None:
            self.status = status

        def send_header(self, _k: str, _v: str) -> None:
            pass

        def end_headers(self) -> None:
            pass

    h1 = _MockHandler("GET")
    assert dispatch_genesis_skills_request(h1, urlparse("/api/genesis/skills/catalog/..%3Ffoo=bar"))
    assert h1.status == 400

    h2 = _MockHandler("POST", json.dumps({"resource_id": "not-a-uuid", "version_id": "bad"}).encode("utf-8"))
    assert dispatch_genesis_skills_request(h2, urlparse("/api/genesis/skills/install"))
    assert h2.status == 400

    # Fork-local HTTP endpoint must return 403 SKILL_GENESIS_FORK_DISABLED by default.
    h3 = _MockHandler("POST", json.dumps({"target_name": "my-copy"}).encode("utf-8"))
    assert dispatch_genesis_skills_request(h3, urlparse("/api/genesis/skills/rb-skill/fork-local"))
    assert h3.status == 403
    assert json.loads(h3.wfile.getvalue().decode("utf-8"))["error"]["code"] == "SKILL_GENESIS_FORK_DISABLED"

    # 2. If _register_in_state fails mid-upgrade, rollback restores v1 cleanly because tx marker is still present.
    raw_v1, sha_v1 = _make_skill_zip({"SKILL.md": _valid_skill_md("rb-skill", "v1")})
    m_v1 = GenesisSkillManifest(
        org_id="org-1", org_name="Acme", resource_id="11111111-1111-4111-8111-111111111111",
        catalog_key="rb-skill", name="回滚测试", version_id="22222222-2222-4222-8222-222222222222",
        version_number=1, version_label="1.0.0", checksum_sha256=sha_v1,
        size_bytes=len(raw_v1), content_kind="prompt_template",
    )
    c_v1 = _FakeSkillClient(manifest=m_v1, bundle_bytes=raw_v1, session=session)
    install_or_upgrade_genesis_skill(m_v1.resource_id, m_v1.version_id, skills_dir=skills_dir, skill_client=c_v1)

    raw_v2, sha_v2 = _make_skill_zip({"SKILL.md": _valid_skill_md("rb-skill", "v2")})
    m_v2 = GenesisSkillManifest(
        org_id="org-1", org_name="Acme", resource_id="11111111-1111-4111-8111-111111111111",
        catalog_key="rb-skill", name="回滚测试", version_id="33333333-3333-4333-8333-333333333333",
        version_number=2, version_label="2.0.0", checksum_sha256=sha_v2,
        size_bytes=len(raw_v2), content_kind="prompt_template",
    )
    c_v2 = _FakeSkillClient(manifest=m_v2, bundle_bytes=raw_v2, session=session)

    def _boom(*_args: Any, **_kwargs: Any) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(installer_mod, "_register_in_state", _boom)
    with pytest.raises(OSError, match="disk full"):
        install_or_upgrade_genesis_skill(m_v2.resource_id, m_v2.version_id, skills_dir=skills_dir, skill_client=c_v2)

    restored_prov = read_genesis_provenance(skills_dir / "rb-skill")
    assert restored_prov is not None and restored_prov.version_label == "1.0.0"

