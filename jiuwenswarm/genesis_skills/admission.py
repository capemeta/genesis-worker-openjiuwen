"""S-3 pre-task online admission verification and Fail-Closed gating for Genesis skills."""

from __future__ import annotations

import asyncio
from contextlib import contextmanager
from dataclasses import dataclass, field
import json
import logging
import os
from pathlib import Path
import tempfile
import threading
import time
from typing import Any, Iterator

import portalocker

from jiuwenswarm.common.utils import get_agent_skills_dir
from jiuwenswarm.genesis_auth.config import get_genesis_auth_dir, load_genesis_auth_config
from jiuwenswarm.genesis_auth.oidc import GenesisAuthService, get_genesis_auth_service
from jiuwenswarm.genesis_auth.store import GenesisSessionRecord, GenesisSessionStore
from jiuwenswarm.genesis_skills.client import GenesisSkillClient, get_genesis_skill_client
from jiuwenswarm.genesis_skills.models import GenesisSkillError, GenesisSkillProvenance
from jiuwenswarm.genesis_skills.provenance import (
    list_installed_genesis_skills,
    summarize_local_provenance,
    verify_local_content_integrity,
)
from jiuwenswarm.server.runtime.skill.skilldev.state_utils import (
    get_skill_enabled,
    load_skill_state,
)

logger = logging.getLogger(__name__)

ADMISSION_SCHEMA_VERSION = 1
VERIFY_BATCH_SIZE = 50
VERIFY_TIMEOUT_SECONDS = 4.0

_THREAD_LOCK = threading.RLock()
_SINGLEFLIGHT_LOCK = threading.Lock()
_INFLIGHT_FUTURES: dict[str, asyncio.Future[AdmissionReconcileResult]] = {}


def _admission_file_path() -> Path:
    return get_genesis_auth_dir() / "genesis_skills_admission.json"


def _admission_lock_path() -> Path:
    return get_genesis_auth_dir() / "genesis_skills_admission.lock"


@contextmanager
def _admission_file_lock() -> Iterator[None]:
    """Serialize cross-process read-modify-write access to genesis_skills_admission.json."""
    lock_path = _admission_lock_path()
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with _THREAD_LOCK:
        lock = portalocker.Lock(str(lock_path), mode="a+", timeout=10.0)
        lock.acquire()
        try:
            yield
        finally:
            try:
                lock.release()
            except (OSError, portalocker.LockException):
                logger.warning("Failed to release genesis_skills_admission.lock")


def _read_admission_unlocked() -> dict[str, Any] | None:
    path = _admission_file_path()
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else None
    except (OSError, ValueError):
        return None


def _write_admission_unlocked(payload: dict[str, Any]) -> None:
    path = _admission_file_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    fd, tmp_name = tempfile.mkstemp(prefix="genesis_admission_", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _identity_list(session: GenesisSessionRecord) -> list[str]:
    return list(session.auth_identity)


def clear_genesis_skills_admission() -> None:
    """Delete persisted admission state (called on logout or auth config change)."""
    try:
        with _admission_file_lock():
            path = _admission_file_path()
            if path.exists():
                path.unlink()
    except Exception as exc:
        logger.debug("Failed to clear genesis_skills_admission.json: %s", exc)


def remove_skill_admission(local_name: str) -> None:
    """Drop a single skill's entry from admission state (called on uninstall)."""
    name = (local_name or "").strip()
    if not name:
        return
    try:
        with _admission_file_lock():
            data = _read_admission_unlocked()
            if not data or not isinstance(data.get("skills"), dict):
                return
            if name in data["skills"]:
                del data["skills"][name]
                _write_admission_unlocked(data)
    except Exception as exc:
        logger.debug("Failed to remove skill admission '%s': %s", name, exc)


def mark_skill_pending_verify(
    local_name: str,
    provenance: GenesisSkillProvenance,
    *,
    session: GenesisSessionRecord,
    platform_base_url: str,
) -> None:
    """Record a newly installed/upgraded skill as pending_verify (never pre-approved)."""
    identity = _identity_list(session)
    norm_base = platform_base_url.strip().rstrip("/")
    with _admission_file_lock():
        existing = _read_admission_unlocked()
        if (
            existing
            and existing.get("auth_identity") == identity
            and existing.get("platform_base_url") == norm_base
            and existing.get("org_id") == provenance.org_id
            and isinstance(existing.get("skills"), dict)
        ):
            skills_map = dict(existing["skills"])
        else:
            skills_map = {}

        skills_map[local_name] = {
            "resource_id": provenance.resource_id,
            "version_id": provenance.version_id,
            "artifact_sha256": provenance.artifact_sha256,
            "status": "pending_verify",
            "reason_code": None,
            "availability_status": "active",
            "latest_version": None,
        }
        _write_admission_unlocked(
            {
                "schema_version": ADMISSION_SCHEMA_VERSION,
                "auth_identity": identity,
                "platform_base_url": norm_base,
                "org_id": provenance.org_id,
                "verified_at": time.time(),
                "skills": skills_map,
            }
        )


def _provenance_matches_context(
    prov: GenesisSkillProvenance,
    *,
    session: GenesisSessionRecord,
    platform_base_url: str,
) -> bool:
    norm_base = platform_base_url.strip().rstrip("/")
    return (
        prov.platform_base_url == norm_base
        and prov.issuer == session.issuer.strip().rstrip("/")
        and prov.user_sub == session.user.sub
        and (not session.user.tenant_id or prov.org_id == session.user.tenant_id)
    )


def get_genesis_blocked_skill_names(
    skills_dir: str | Path | None = None,
    *,
    session_store: GenesisSessionStore | None = None,
) -> list[str]:
    """Return installed Genesis skill names that must be blocked from execution (Fail-Closed).

    Zero-overhead fast path: when no Genesis-managed skills exist in ``skills_dir``,
    returns ``[]`` without touching auth state or network.
    """
    installed = list_installed_genesis_skills(Path(skills_dir) if skills_dir is not None else None)
    if not installed:
        return []

    store = session_store if session_store is not None else GenesisSessionStore()
    session = store.load()
    if session is None:
        return sorted(installed.keys())

    cfg = load_genesis_auth_config()
    norm_base = cfg.platform_base_url.strip().rstrip("/")
    with _admission_file_lock():
        admission = _read_admission_unlocked()
    identity = _identity_list(session)
    admission_valid_header = (
        admission is not None
        and admission.get("auth_identity") == identity
        and admission.get("platform_base_url") == norm_base
        and isinstance(admission.get("skills"), dict)
    )
    admission_skills: dict[str, Any] = admission["skills"] if admission_valid_header else {}

    blocked: list[str] = []
    for local_name, prov in installed.items():
        if prov is None:
            blocked.append(local_name)
            continue
        if not _provenance_matches_context(prov, session=session, platform_base_url=norm_base):
            blocked.append(local_name)
            continue
        if not admission_valid_header or admission.get("org_id") != prov.org_id:
            blocked.append(local_name)
            continue
        entry = admission_skills.get(local_name)
        if not isinstance(entry, dict):
            blocked.append(local_name)
            continue
        if (
            entry.get("status") != "allowed"
            or entry.get("resource_id") != prov.resource_id
            or entry.get("version_id") != prov.version_id
            or str(entry.get("artifact_sha256") or "").lower() != prov.artifact_sha256
        ):
            blocked.append(local_name)
    return sorted(blocked)


@dataclass
class AdmissionReconcileResult:
    """Outcome of one S-3 online reconciliation pass."""

    checked_count: int = 0
    blocked_skills: dict[str, str] = field(default_factory=dict)
    allowed_skills: list[str] = field(default_factory=list)
    changed: bool = False
    verified_at: float = 0.0
    details: dict[str, dict[str, Any]] = field(default_factory=dict)


def _build_blocked_entry(
    prov: GenesisSkillProvenance | None,
    reason_code: str,
) -> dict[str, Any]:
    return {
        "resource_id": prov.resource_id if prov else "",
        "version_id": prov.version_id if prov else "",
        "artifact_sha256": prov.artifact_sha256 if prov else "",
        "status": "blocked",
        "reason_code": reason_code,
        "availability_status": None,
        "latest_version": None,
    }


def verify_installed_skills_sync(
    skills_dir: str | Path | None = None,
    *,
    only_enabled: bool = True,
    auth_service: GenesisAuthService | None = None,
    skill_client: GenesisSkillClient | None = None,
    timeout_seconds: float = VERIFY_TIMEOUT_SECONDS,
) -> AdmissionReconcileResult:
    """Synchronously run S-3 batch verification and update genesis_skills_admission.json.

    Never raises on network/auth errors — always degrades Fail-Closed for enterprise
    skills while keeping personal/builtin skills unaffected.
    """
    root = Path(skills_dir) if skills_dir is not None else get_agent_skills_dir()
    installed = list_installed_genesis_skills(root)
    if not installed:
        return AdmissionReconcileResult(checked_count=0, verified_at=time.time())

    auth = auth_service if auth_service is not None else get_genesis_auth_service()
    client = skill_client if skill_client is not None else get_genesis_skill_client()
    state = load_skill_state(skills_dir=root)
    previous_blocked = set(get_genesis_blocked_skill_names(root, session_store=auth._store))  # noqa: SLF001

    targets: dict[str, GenesisSkillProvenance | None] = {}
    for name, prov in installed.items():
        if only_enabled and not get_skill_enabled(state, name):
            continue
        targets[name] = prov
    if not targets:
        return AdmissionReconcileResult(checked_count=0, verified_at=time.time())

    now = time.time()
    session = auth._store.load()  # noqa: SLF001
    cfg = auth.get_config()
    norm_base = cfg.platform_base_url.strip().rstrip("/")

    entries: dict[str, dict[str, Any]] = {}
    to_verify: list[tuple[str, GenesisSkillProvenance]] = []

    if session is None:
        for name, prov in targets.items():
            entries[name] = _build_blocked_entry(prov, "NOT_AUTHENTICATED")
    else:
        for name, prov in targets.items():
            if prov is None:
                entries[name] = _build_blocked_entry(None, "PROVENANCE_CORRUPT")
                continue
            if not _provenance_matches_context(prov, session=session, platform_base_url=norm_base):
                entries[name] = _build_blocked_entry(prov, "AUTH_CONTEXT_MISMATCH")
                continue
            if not verify_local_content_integrity(root / name, prov):
                entries[name] = _build_blocked_entry(prov, "LOCAL_TAMPERED")
                continue
            to_verify.append((name, prov))

    verified_org_id = session.user.tenant_id if session is not None else ""
    if to_verify and session is not None:
        for offset in range(0, len(to_verify), VERIFY_BATCH_SIZE):
            batch = to_verify[offset : offset + VERIFY_BATCH_SIZE]
            payload_items = [
                {
                    "resource_id": prov.resource_id,
                    "version_id": prov.version_id,
                    "checksum_sha256": prov.artifact_sha256,
                }
                for _, prov in batch
            ]
            try:
                resp = client.verify_batch(payload_items, timeout_seconds=timeout_seconds)
                resp_org = str(resp.get("org_id") or "").strip()
                if resp_org:
                    verified_org_id = resp_org
                raw_results = resp.get("results") or []
                by_key: dict[tuple[str, str], dict[str, Any]] = {}
                for item in raw_results:
                    if isinstance(item, dict):
                        key = (str(item.get("resource_id") or ""), str(item.get("version_id") or ""))
                        by_key[key] = item
                for name, prov in batch:
                    if resp_org and prov.org_id != resp_org:
                        entries[name] = _build_blocked_entry(prov, "ORG_MISMATCH")
                        continue
                    match = by_key.get((prov.resource_id, prov.version_id))
                    if not isinstance(match, dict):
                        entries[name] = _build_blocked_entry(prov, "VERIFY_RESULT_MISSING")
                        continue
                    allowed = match.get("allowed") is True
                    entries[name] = {
                        "resource_id": prov.resource_id,
                        "version_id": prov.version_id,
                        "artifact_sha256": prov.artifact_sha256,
                        "status": "allowed" if allowed else "blocked",
                        "reason_code": None if allowed else str(match.get("reason_code") or "UNAUTHORIZED"),
                        "availability_status": match.get("availability_status"),
                        "latest_version": match.get("latest_version"),
                    }
            except GenesisSkillError as exc:
                reason = (
                    "SKILL_SCOPE_MISSING"
                    if exc.code == "SKILL_SCOPE_MISSING"
                    else ("AUTH_EXPIRED" if exc.http_status == 401 else "OFFLINE_UNVERIFIED")
                )
                for name, prov in batch:
                    entries[name] = _build_blocked_entry(prov, reason)
            except Exception as exc:
                logger.warning("Unexpected error during Genesis skills S-3 verification: %s", type(exc).__name__)
                for name, prov in batch:
                    entries[name] = _build_blocked_entry(prov, "OFFLINE_UNVERIFIED")

    # Reload session before persisting in case token refresh cleared an invalid_grant session.
    latest_session = auth._store.load()  # noqa: SLF001
    if latest_session is not None and session is not None and latest_session.auth_identity == session.auth_identity:
        identity = _identity_list(latest_session)
        with _admission_file_lock():
            existing = _read_admission_unlocked()
            if (
                existing
                and existing.get("auth_identity") == identity
                and existing.get("platform_base_url") == norm_base
                and isinstance(existing.get("skills"), dict)
            ):
                merged = {k: v for k, v in existing["skills"].items() if k in installed}
            else:
                merged = {}
            merged.update(entries)
            _write_admission_unlocked(
                {
                    "schema_version": ADMISSION_SCHEMA_VERSION,
                    "auth_identity": identity,
                    "platform_base_url": norm_base,
                    "org_id": verified_org_id or (next((p.org_id for p in targets.values() if p), "")),
                    "verified_at": now,
                    "skills": merged,
                }
            )
    else:
        clear_genesis_skills_admission()

    current_blocked = set(get_genesis_blocked_skill_names(root, session_store=auth._store))  # noqa: SLF001
    blocked_reasons = {
        name: str(entry.get("reason_code") or "BLOCKED")
        for name, entry in entries.items()
        if entry.get("status") != "allowed"
    }
    allowed_names = sorted(name for name, entry in entries.items() if entry.get("status") == "allowed")
    return AdmissionReconcileResult(
        checked_count=len(targets),
        blocked_skills=blocked_reasons,
        allowed_skills=allowed_names,
        changed=(current_blocked != previous_blocked),
        verified_at=now,
        details=entries,
    )


async def reconcile_genesis_skills_for_turn(
    skills_dir: str | Path | None = None,
    *,
    auth_service: GenesisAuthService | None = None,
    skill_client: GenesisSkillClient | None = None,
) -> AdmissionReconcileResult:
    """Async singleflight entry point invoked before every new Agent turn."""
    root = Path(skills_dir) if skills_dir is not None else get_agent_skills_dir()
    key = str(root.resolve())
    loop = asyncio.get_running_loop()

    with _SINGLEFLIGHT_LOCK:
        existing = _INFLIGHT_FUTURES.get(key)
        if existing is not None and not existing.done():
            is_owner = False
            future = existing
        else:
            future = loop.create_future()
            _INFLIGHT_FUTURES[key] = future
            is_owner = True

    if not is_owner:
        return await asyncio.shield(future)

    try:
        result = await asyncio.to_thread(
            verify_installed_skills_sync,
            root,
            only_enabled=True,
            auth_service=auth_service,
            skill_client=skill_client,
        )
        if not future.done():
            future.set_result(result)
        return result
    except Exception as exc:
        if not future.done():
            future.set_exception(exc)
        raise
    finally:
        with _SINGLEFLIGHT_LOCK:
            if _INFLIGHT_FUTURES.get(key) is future:
                del _INFLIGHT_FUTURES[key]


def get_installed_genesis_status(
    skills_dir: str | Path | None = None,
    *,
    auth_service: GenesisAuthService | None = None,
) -> dict[str, Any]:
    """Return frontend-safe status map of all installed Genesis skills (no network call)."""
    root = Path(skills_dir) if skills_dir is not None else get_agent_skills_dir()
    installed = list_installed_genesis_skills(root)
    auth = auth_service if auth_service is not None else get_genesis_auth_service()
    session = auth._store.load()  # noqa: SLF001
    cfg = auth.get_config()
    norm_base = cfg.platform_base_url.strip().rstrip("/")
    with _admission_file_lock():
        admission = _read_admission_unlocked()
    identity = _identity_list(session) if session is not None else None
    header_matches = (
        session is not None
        and admission is not None
        and admission.get("auth_identity") == identity
        and admission.get("platform_base_url") == norm_base
        and isinstance(admission.get("skills"), dict)
    )
    admission_skills: dict[str, Any] = admission["skills"] if header_matches else {}

    items: dict[str, dict[str, Any]] = {}
    for local_name, prov in installed.items():
        summary = summarize_local_provenance(local_name, prov)
        if prov is None:
            summary.update(status="blocked", reason_code="PROVENANCE_CORRUPT", latest_version=None)
        elif session is None:
            summary.update(status="blocked", reason_code="NOT_AUTHENTICATED", latest_version=None)
        elif not _provenance_matches_context(prov, session=session, platform_base_url=norm_base):
            summary.update(status="blocked", reason_code="AUTH_CONTEXT_MISMATCH", latest_version=None)
        else:
            entry = admission_skills.get(local_name)
            if (
                isinstance(entry, dict)
                and entry.get("resource_id") == prov.resource_id
                and entry.get("version_id") == prov.version_id
                and str(entry.get("artifact_sha256") or "").lower() == prov.artifact_sha256
            ):
                summary.update(
                    status=str(entry.get("status") or "pending_verify"),
                    reason_code=entry.get("reason_code"),
                    availability_status=entry.get("availability_status"),
                    latest_version=entry.get("latest_version"),
                )
            else:
                summary.update(
                    status="pending_verify",
                    reason_code=None,
                    availability_status="active",
                    latest_version=None,
                )
        items[local_name] = summary

    return {
        "authenticated": session is not None,
        "verified_at": admission.get("verified_at") if header_matches and admission else None,
        "skills": items,
    }


def format_blocked_reason_zh(reason_code: str | None) -> str:
    """Human-readable Chinese explanation for S-3 blocked reason codes."""
    mapping = {
        "NOT_AUTHENTICATED": "当前未登录启元 AI 账号",
        "AUTH_CONTEXT_MISMATCH": "当前登录账号或所属组织与该技能来源不一致",
        "ORG_MISMATCH": "所属组织不一致",
        "LOCAL_TAMPERED": "本地只读技能内容已被修改，校验未通过",
        "PROVENANCE_CORRUPT": "本地技能溯源信息损坏",
        "OFFLINE_UNVERIFIED": "当前离线或无法连接启元平台完成在线授权复核",
        "AUTH_EXPIRED": "启元 AI 登录态已过期，请重新登录",
        "SKILL_SCOPE_MISSING": "当前登录会话缺少企业技能权限，请重新登录",
        "VERSION_REVOKED": "该技能版本已被组织强制撤回",
        "TARGET_NOT_SUPPORTED": "组织已关闭该技能在 WorkPal 桌面端的适用权限",
        "SKILL_DISABLED": "该技能已被组织停用",
        "UNAUTHORIZED": "当前账号已失去该技能的使用授权",
        "DISTRIBUTION_DISABLED": "组织管理员已关闭桌面端技能分发",
        "CHECKSUM_MISMATCH": "技能包摘要与服务端不一致",
        "NOT_FOUND": "组织中已不存在该技能或版本",
    }
    return mapping.get(str(reason_code or ""), "当前无法确认该组织技能的使用授权")
