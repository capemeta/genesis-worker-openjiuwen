"""Transactional S-2 installer, verifier, and fork-to-local helper for Genesis skills."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import io
import json
import logging
from pathlib import Path, PurePosixPath
import re
import shutil
import tempfile
from typing import Any
import uuid
import zipfile

import yaml

from jiuwenswarm.common.builtin_skills import builtin_catalog_name_conflict
from jiuwenswarm.common.utils import get_agent_skills_dir
from jiuwenswarm.genesis_auth.oidc import GenesisAuthService, get_genesis_auth_service
from jiuwenswarm.genesis_skills.admission import mark_skill_pending_verify
from jiuwenswarm.genesis_skills.client import GenesisSkillClient, get_genesis_skill_client
from jiuwenswarm.genesis_skills.models import (
    GenesisSkillError,
    GenesisSkillManifest,
    GenesisSkillProvenance,
)
from jiuwenswarm.genesis_skills.provenance import (
    GENESIS_SKILL_SOURCE,
    is_genesis_managed_skill,
    read_genesis_provenance,
    verify_local_content_integrity,
    write_genesis_provenance,
)
from jiuwenswarm.server.runtime.marketplace.hub_package_downloader import (
    HubDownloadError,
    HubPackageDownloader,
)
from jiuwenswarm.server.runtime.skill.archive_store import (
    ARCHIVE_DIRNAME,
    CHECKSUM_ALGO_VERSION,
    atomic_write_json,
    compute_content_checksum,
    version_content_dir,
    write_skillhub_first_install_index,
)
from jiuwenswarm.server.runtime.skill.skilldev.state_utils import (
    load_skill_state,
    set_skill_enabled,
)
from jiuwenswarm.server.runtime.skill.skillpack import (
    SkillPackValidationError,
    _read_skill_document,
)
from jiuwenswarm.server.runtime.skill.skillpack_install import (
    _package_root,
    inventory_mutex,
)

logger = logging.getLogger(__name__)

_LOCAL_NAME_RE = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
_MAX_LOCAL_NAME_LEN = 64
_MAX_BUNDLE_BYTES = 32 * 1024 * 1024
_PORTABLE_EXTENSIONS = frozenset(
    {
        ".md",
        ".txt",
        ".yaml",
        ".yml",
        ".json",
        ".csv",
        ".tsv",
        ".pdf",
        ".docx",
        ".xlsx",
        ".pptx",
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".webp",
    }
)
_EXECUTABLE_PREFIXES = (b"\x7fELF", b"MZ", b"\xcf\xfa\xed\xfe", b"#!")
# Enterprise strong-governance default: disallow forking managed org skills into unmanaged offline local copies
# until explicitly permitted by a Platform-issued skill/tenant policy.
GENESIS_SKILL_LOCAL_FORK_ENABLED = False


def is_valid_local_skill_name(name: str | None) -> bool:
    """Validate skill folder / frontmatter name against Agent Skills & WorkPal rules."""
    text = (name or "").strip()
    return bool(text) and len(text) <= _MAX_LOCAL_NAME_LEN and bool(_LOCAL_NAME_RE.fullmatch(text))


def _tx_root(skills_dir: Path) -> Path:
    path = skills_dir / ".skillpack" / "genesis-tx"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _state_file(skills_dir: Path) -> Path:
    return skills_dir / "skills_state.json"


def _write_state_file(skills_dir: Path, state: dict[str, Any]) -> None:
    atomic_write_json(_state_file(skills_dir), state)


def _register_in_state(
    skills_dir: Path,
    local_name: str,
    *,
    source: str,
    description: str,
) -> None:
    state = load_skill_state(skills_dir=skills_dir)
    raw_local = state.get("local_skills")
    local_skills: list[dict[str, Any]] = [
        item for item in (raw_local if isinstance(raw_local, list) else [])
        if isinstance(item, dict) and str(item.get("name") or "").strip() != local_name
    ]
    local_skills.append(
        {
            "name": local_name,
            "source": source,
            "description": description[:500],
            "installed_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }
    )
    state["local_skills"] = local_skills
    # Preserve existing enabled toggle on upgrades; default enabled for fresh installs.
    configs = state.get("skill_configs")
    if not isinstance(configs, dict) or local_name not in configs:
        set_skill_enabled(state, local_name, True)
    _write_state_file(skills_dir, state)


def recover_interrupted_transactions(skills_dir: Path) -> None:
    """Roll back any interrupted Genesis install/upgrade transaction before mutations."""
    root = _tx_root(skills_dir)
    with inventory_mutex(skills_dir):
        for tx_dir in sorted(root.iterdir() if root.exists() else []):
            if not tx_dir.is_dir():
                continue
            journal_path = tx_dir / "journal.json"
            if not journal_path.is_file():
                shutil.rmtree(tx_dir, ignore_errors=True)
                continue
            try:
                journal = json.loads(journal_path.read_text(encoding="utf-8"))
                if isinstance(journal, dict) and journal.get("state") == "committing":
                    _rollback_transaction(skills_dir, tx_dir, journal)
                    logger.warning("genesis.skills.install.recovered tx=%s", tx_dir.name)
            except Exception as exc:
                logger.error("genesis.skills.install.recovery_failed tx=%s error=%s", tx_dir.name, exc)
                raise GenesisSkillError(
                    "INSTALL_RECOVERY_REQUIRED",
                    "检测到未完成的组织技能安装事务且自动恢复失败",
                    hint=f"请检查本地技能目录并重试（保留事务目录：{tx_dir.name}）。",
                    http_status=500,
                ) from exc
            shutil.rmtree(tx_dir, ignore_errors=True)


def _rollback_transaction(skills_dir: Path, tx_dir: Path, journal: dict[str, Any]) -> None:
    local_name = str(journal.get("local_name") or "").strip()
    if not local_name or "/" in local_name or "\\" in local_name or local_name.startswith("."):
        return
    dest = skills_dir / local_name
    backup_dir = tx_dir / "backup"
    marker = dest / ".archive" / "genesis-tx-id"

    if dest.exists() and not dest.is_symlink():
        if marker.is_file() and marker.read_text(encoding="utf-8").strip() == tx_dir.name:
            shutil.rmtree(dest)
    if backup_dir.is_dir() and not dest.exists():
        backup_dir.replace(dest)

    state_backup = tx_dir / "skills_state.json.bak"
    state_target = _state_file(skills_dir)
    if journal.get("state_existed") and state_backup.is_file():
        tmp = state_target.with_name(".skills_state.json.recover")
        shutil.copyfile(state_backup, tmp)
        tmp.replace(state_target)
    elif journal.get("state_existed") is False:
        state_target.unlink(missing_ok=True)


def validate_genesis_package_content(root: Path, expected_name: str) -> dict[str, Any]:
    """Defense-in-depth validation for WorkPal-side pure-instruction & template skills."""
    if not is_valid_local_skill_name(expected_name):
        raise GenesisSkillError(
            "INVALID_PORTABLE_NAME",
            f"技能标识不符合桌面端命名规范：{expected_name}",
            http_status=400,
        )
    seen_casefold: set[str] = set()
    for path in root.rglob("*"):
        if path.is_symlink():
            raise GenesisSkillError("SKILL_PACKAGE_UNSAFE", "组织技能包不允许包含符号链接", http_status=400)
        rel = path.relative_to(root).as_posix()
        if rel == ARCHIVE_DIRNAME or rel.startswith(f"{ARCHIVE_DIRNAME}/"):
            raise GenesisSkillError("SKILL_PACKAGE_UNSAFE", "组织技能包不允许包含 .archive 目录", http_status=400)
        folded = rel.casefold()
        if folded in seen_casefold:
            raise GenesisSkillError(
                "SKILL_PACKAGE_UNSAFE",
                f"组织技能包存在大小写冲突路径（Windows 不兼容）：{rel}",
                http_status=400,
            )
        seen_casefold.add(folded)
        if not path.is_file():
            continue
        ext = PurePosixPath(rel.lower()).suffix
        if ext not in _PORTABLE_EXTENSIONS:
            raise GenesisSkillError(
                "SKILL_CONTENT_UNSUPPORTED",
                f"首期桌面端不支持此文件类型：{rel}",
                http_status=400,
            )
        raw = path.read_bytes()
        if raw.startswith(_EXECUTABLE_PREFIXES):
            raise GenesisSkillError(
                "SKILL_CONTENT_UNSUPPORTED",
                f"组织技能包包含可执行文件内容：{rel}",
                http_status=400,
            )
        if ext in {".docx", ".xlsx", ".pptx"}:
            try:
                with zipfile.ZipFile(io.BytesIO(raw)) as office:
                    if any("vbaproject" in item.lower() or "/embeddings/" in item.lower() for item in office.namelist()):
                        raise GenesisSkillError(
                            "SKILL_CONTENT_UNSUPPORTED",
                            f"模板文件包含宏或嵌入对象：{rel}",
                            http_status=400,
                        )
            except zipfile.BadZipFile as exc:
                raise GenesisSkillError(
                    "SKILL_PACKAGE_INVALID",
                    f"Office 模板格式无效：{rel}",
                    http_status=400,
                ) from exc

    skill_md = root / "SKILL.md"
    if not skill_md.is_file():
        raise GenesisSkillError("SKILL_PACKAGE_INVALID", "技能包缺少根目录 SKILL.md", http_status=400)
    try:
        meta, _ = _read_skill_document(skill_md)
    except SkillPackValidationError as exc:
        raise GenesisSkillError("SKILL_PACKAGE_INVALID", f"SKILL.md 格式无效：{exc}", http_status=400) from exc

    if meta.get("name") != expected_name:
        raise GenesisSkillError(
            "SKILL_PACKAGE_INVALID",
            f"SKILL.md 中的 name（{meta.get('name')}）与技能标识（{expected_name}）不一致",
            http_status=400,
        )
    desc = meta.get("description")
    if not isinstance(desc, str) or not desc.strip():
        raise GenesisSkillError("SKILL_PACKAGE_INVALID", "SKILL.md 缺少有效 description", http_status=400)
    return meta


def _classify_local_conflict(
    skills_dir: Path,
    local_name: str,
    *,
    platform_base_url: str,
    org_id: str,
    resource_id: str,
    version_id: str,
    artifact_sha256: str,
) -> tuple[str, dict[str, Any]]:
    dest = skills_dir / local_name
    if dest.is_symlink():
        return "conflict_blocked", {"reason": "本地同名路径是符号链接"}
    if not dest.exists():
        builtin_conflict = builtin_catalog_name_conflict(skills_dir, local_name)
        if builtin_conflict:
            return "conflict_blocked", {"reason": builtin_conflict}
        return "install", {}

    if not is_genesis_managed_skill(dest):
        return "conflict_blocked", {"reason": "本地已存在同名的个人技能或市场技能，禁止覆盖"}

    prov = read_genesis_provenance(dest)
    if prov is None:
        return "conflict_blocked", {"reason": "本地同名组织技能的溯源信息损坏，请先卸载后重试"}

    norm_base = platform_base_url.strip().rstrip("/")
    if prov.platform_base_url != norm_base or prov.org_id != org_id or prov.resource_id != resource_id:
        return "conflict_foreign_org", {
            "existing_org_id": prov.org_id,
            "existing_org_name": prov.org_name,
            "existing_resource_id": prov.resource_id,
        }

    if (
        prov.version_id == version_id
        and prov.artifact_sha256 == artifact_sha256
        and verify_local_content_integrity(dest, prov)
    ):
        return "noop_reuse", {"provenance": prov}

    return "upgrade_or_repair", {"previous_provenance": prov}


def _prepare_staged_skill_dir(
    source_root: Path,
    staged_dest: Path,
    provenance: GenesisSkillProvenance,
    tx_id: str,
) -> None:
    shutil.copytree(source_root, staged_dest)
    storage_id = f"ver-{uuid.uuid4().hex[:12]}"
    content_dir = version_content_dir(staged_dest, storage_id)
    content_dir.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source_root, content_dir)
    write_skillhub_first_install_index(
        staged_dest,
        version=provenance.version_label or f"v{provenance.version_number}",
        asset_id=provenance.resource_id,
        storage_id=storage_id,
        checksum_sha256=provenance.content_sha256,
    )
    write_genesis_provenance(staged_dest, provenance)
    marker = staged_dest / ".archive" / "genesis-tx-id"
    marker.write_text(tx_id, encoding="utf-8")


def install_or_upgrade_genesis_skill(
    resource_id: str,
    version_id: str,
    *,
    skills_dir: Path | None = None,
    auth_service: GenesisAuthService | None = None,
    skill_client: GenesisSkillClient | None = None,
    downloader: HubPackageDownloader | None = None,
) -> dict[str, Any]:
    """Install or upgrade one fixed-version Genesis Platform skill with full verification."""
    root = Path(skills_dir) if skills_dir is not None else get_agent_skills_dir()
    root.mkdir(parents=True, exist_ok=True)
    recover_interrupted_transactions(root)

    client = skill_client if skill_client is not None else get_genesis_skill_client()
    dl = downloader if downloader is not None else HubPackageDownloader()

    # Step 1 (lock-free): fetch & verify S-2 manifest
    manifest, configured_base, session = client.fetch_manifest(resource_id, version_id)
    if session.user.tenant_id and session.user.tenant_id != manifest.org_id:
        raise GenesisSkillError(
            "ORG_MISMATCH",
            "技能分发清单所属组织与当前登录账号不一致",
            http_status=403,
        )
    if manifest.size_bytes > _MAX_BUNDLE_BYTES:
        raise GenesisSkillError("SKILL_BUNDLE_TOO_LARGE", "组织技能包超过 32 MiB 上限", http_status=413)
    if manifest.content_kind != "prompt_template":
        raise GenesisSkillError(
            "SCRIPTS_NOT_SUPPORTED",
            "首期桌面端仅支持纯说明与模板类组织技能，暂不支持含脚本技能",
            http_status=409,
        )
    local_name = manifest.catalog_key.strip()
    if not is_valid_local_skill_name(local_name):
        raise GenesisSkillError(
            "INVALID_PORTABLE_NAME",
            f"技能标识不合法：{local_name}",
            http_status=400,
        )

    # Lock-free pre-check: fast repeat-install convergence or early conflict rejection before downloading ZIP.
    pre_action, pre_info = _classify_local_conflict(
        root,
        local_name,
        platform_base_url=configured_base,
        org_id=manifest.org_id,
        resource_id=manifest.resource_id,
        version_id=manifest.version_id,
        artifact_sha256=manifest.checksum_sha256,
    )
    if pre_action == "noop_reuse":
        prov: GenesisSkillProvenance = pre_info["provenance"]
        return {
            "success": True,
            "action": "reused",
            "local_name": local_name,
            "resource_id": manifest.resource_id,
            "version_id": manifest.version_id,
            "version_label": manifest.version_label,
            "provenance": prov.to_dict(),
        }
    if pre_action == "conflict_foreign_org":
        raise GenesisSkillError(
            "SKILL_ORG_CONFLICT",
            f"本地已存在来自其他组织（{pre_info.get('existing_org_name') or '未知组织'}）的同名技能「{local_name}」",
            hint="请先在「我的技能」中卸载原组织技能后再安装当前组织版本。",
            http_status=409,
            detail=pre_info,
        )
    if pre_action == "conflict_blocked":
        raise GenesisSkillError(
            "SKILL_NAME_CONFLICT",
            f"无法安装「{local_name}」：{pre_info.get('reason') or '本地存在同名技能冲突'}",
            hint="为保护您的本地技能，系统不会静默覆盖同名技能。",
            http_status=409,
            detail=pre_info,
        )

    # Step 2 (lock-free): download ZIP, verify digest, extract & run defense-in-depth checks.
    raw_zip, header_sha = client.download_bundle(
        manifest.resource_id,
        manifest.version_id,
        bundle_path=manifest.bundle_path,
        max_bytes=_MAX_BUNDLE_BYTES,
    )
    actual_sha = hashlib.sha256(raw_zip).hexdigest()
    if actual_sha != manifest.checksum_sha256 or (header_sha and header_sha != manifest.checksum_sha256):
        raise GenesisSkillError(
            "CHECKSUM_MISMATCH",
            "组织技能包完整性校验失败（SHA-256 不匹配），已拒绝安装",
            http_status=409,
        )

    work_root = root / ".skillpack"
    work_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="genesis-stage-", dir=work_root) as tmp_str:
        staging = Path(tmp_str)
        extracted = staging / "extracted"
        try:
            dl.extract_zip(raw_zip, extracted)
            pkg_root = _package_root(extracted)
        except (HubDownloadError, SkillPackValidationError) as exc:
            raise GenesisSkillError("SKILL_PACKAGE_INVALID", f"技能包解压校验失败：{exc}", http_status=400) from exc

        meta = validate_genesis_package_content(pkg_root, local_name)
        content_sha = compute_content_checksum(pkg_root)
        provenance = GenesisSkillProvenance(
            schema_version=1,
            source=GENESIS_SKILL_SOURCE,
            issuer=session.issuer.strip().rstrip("/"),
            platform_base_url=configured_base.strip().rstrip("/"),
            user_sub=session.user.sub,
            org_id=manifest.org_id,
            org_name=manifest.org_name,
            resource_id=manifest.resource_id,
            catalog_key=manifest.catalog_key,
            display_name=manifest.name,
            version_id=manifest.version_id,
            version_number=manifest.version_number,
            version_label=manifest.version_label,
            digest_algorithm="sha256",
            artifact_sha256=actual_sha,
            content_sha256=content_sha,
            checksum_algo_version=CHECKSUM_ALGO_VERSION,
            content_kind=manifest.content_kind,
            installed_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        )

        # Step 3 (locked): TOCTOU re-check + transactional swap
        with inventory_mutex(root):
            action, info = _classify_local_conflict(
                root,
                local_name,
                platform_base_url=configured_base,
                org_id=manifest.org_id,
                resource_id=manifest.resource_id,
                version_id=manifest.version_id,
                artifact_sha256=actual_sha,
            )
            if action == "noop_reuse":
                return {
                    "success": True,
                    "action": "reused",
                    "local_name": local_name,
                    "resource_id": manifest.resource_id,
                    "version_id": manifest.version_id,
                    "version_label": manifest.version_label,
                    "provenance": info["provenance"].to_dict(),
                }
            if action == "conflict_foreign_org":
                raise GenesisSkillError(
                    "SKILL_ORG_CONFLICT",
                    f"本地已存在来自其他组织（{info.get('existing_org_name') or '未知组织'}）的同名技能「{local_name}」",
                    hint="请先在「我的技能」中卸载原组织技能后再安装。",
                    http_status=409,
                    detail=info,
                )
            if action == "conflict_blocked":
                raise GenesisSkillError(
                    "SKILL_NAME_CONFLICT",
                    f"无法安装「{local_name}」：{info.get('reason') or '本地存在同名技能冲突'}",
                    http_status=409,
                    detail=info,
                )

            tx_id = uuid.uuid4().hex
            tx_dir = _tx_root(root) / tx_id
            tx_dir.mkdir(parents=True, exist_ok=True)
            staged_dest = staging / local_name
            _prepare_staged_skill_dir(pkg_root, staged_dest, provenance, tx_id)

            state_target = _state_file(root)
            state_existed = state_target.exists()
            if state_existed:
                shutil.copyfile(state_target, tx_dir / "skills_state.json.bak")
            journal = {
                "state": "committing",
                "local_name": local_name,
                "action": action,
                "state_existed": state_existed,
            }
            atomic_write_json(tx_dir / "journal.json", journal)

            dest = root / local_name
            backup_dir = tx_dir / "backup"
            try:
                if dest.exists():
                    try:
                        dest.replace(backup_dir)
                    except PermissionError as exc:
                        raise GenesisSkillError(
                            "SKILL_UPGRADE_IN_USE",
                            f"技能「{manifest.name}」正在被运行中的任务使用，暂时无法升级",
                            hint="请等待当前任务完成后重试升级，原版本保持完整可用。",
                            http_status=409,
                        ) from exc
                staged_dest.replace(dest)
                _register_in_state(
                    root,
                    local_name,
                    source=GENESIS_SKILL_SOURCE,
                    description=str(meta.get("description") or manifest.name),
                )
                journal["state"] = "committed"
                atomic_write_json(tx_dir / "journal.json", journal)
                # Remove tx marker only after journal is committed so rollback still owns dest on failure.
                (dest / ".archive" / "genesis-tx-id").unlink(missing_ok=True)
            except BaseException:
                try:
                    _rollback_transaction(root, tx_dir, journal)
                except Exception as rollback_err:
                    logger.error("genesis.skills.install.rollback_failed tx=%s err=%s", tx_id, rollback_err)
                shutil.rmtree(tx_dir, ignore_errors=True)
                raise
            shutil.rmtree(tx_dir, ignore_errors=True)

    # Record as pending_verify (never pre-approved); next new task runs S-3 online verification.
    mark_skill_pending_verify(
        local_name,
        provenance,
        session=session,
        platform_base_url=configured_base,
    )
    return {
        "success": True,
        "action": "upgraded" if action == "upgrade_or_repair" else "installed",
        "local_name": local_name,
        "resource_id": manifest.resource_id,
        "version_id": manifest.version_id,
        "version_label": manifest.version_label,
        "provenance": provenance.to_dict(),
    }


def _rewrite_skill_md_name(skill_md_path: Path, new_name: str) -> str:
    raw = skill_md_path.read_text(encoding="utf-8")
    meta, body = _read_skill_document(skill_md_path)
    updated_meta = dict(meta)
    updated_meta["name"] = new_name
    frontmatter_yaml = yaml.safe_dump(updated_meta, allow_unicode=True, sort_keys=False).strip()
    rewritten = f"---\n{frontmatter_yaml}\n---\n\n{body.lstrip()}"
    skill_md_path.write_text(rewritten, encoding="utf-8")
    return str(updated_meta.get("description") or new_name)


def fork_genesis_skill_to_local(
    local_name: str,
    target_name: str,
    *,
    skills_dir: Path | None = None,
    allow_fork: bool = GENESIS_SKILL_LOCAL_FORK_ENABLED,
) -> dict[str, Any]:
    """Copy a read-only Genesis-managed skill into a standalone editable personal skill.

    Disabled by default under strong enterprise governance so managed organization skills
    cannot bypass S-3 online verification or anti-exfiltration controls.
    """
    if not allow_fork:
        raise GenesisSkillError(
            "SKILL_GENESIS_FORK_DISABLED",
            "启元AI 组织托管技能受企业策略保护，暂不支持另存为离线个人技能",
            hint="如需修改或派生模板，请联系组织管理员在启元 Studio 中维护。",
            http_status=403,
        )
    src_name = (local_name or "").strip()
    dst_name = (target_name or "").strip()
    if not is_valid_local_skill_name(src_name):
        raise GenesisSkillError("INVALID_SKILL_NAME", "源技能名称无效", http_status=400)
    if not is_valid_local_skill_name(dst_name):
        raise GenesisSkillError(
            "INVALID_TARGET_NAME",
            "新技能名称必须以小写字母开头，仅含小写字母、数字和连字符（≤64 字符）",
            http_status=400,
        )
    if dst_name == src_name:
        raise GenesisSkillError("SKILL_NAME_CONFLICT", "另存为的个人技能名称不能与原组织技能重名", http_status=409)

    root = Path(skills_dir) if skills_dir is not None else get_agent_skills_dir()
    with inventory_mutex(root):
        src_dir = root / src_name
        if not src_dir.is_dir() or not is_genesis_managed_skill(src_dir):
            raise GenesisSkillError("SKILL_NOT_FOUND", f"未找到组织托管技能：{src_name}", http_status=404)
        dst_dir = root / dst_name
        if dst_dir.exists() or dst_dir.is_symlink():
            raise GenesisSkillError("SKILL_NAME_CONFLICT", f"本地已存在同名技能：{dst_name}", http_status=409)
        builtin_conflict = builtin_catalog_name_conflict(root, dst_name)
        if builtin_conflict:
            raise GenesisSkillError("SKILL_NAME_CONFLICT", builtin_conflict, http_status=409)

        work_root = root / ".skillpack"
        work_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="genesis-fork-", dir=work_root) as tmp_str:
            staged = Path(tmp_str) / dst_name
            shutil.copytree(
                src_dir,
                staged,
                ignore=shutil.ignore_patterns(ARCHIVE_DIRNAME, "__pycache__", "*.pyc"),
            )
            description = _rewrite_skill_md_name(staged / "SKILL.md", dst_name)
            staged.replace(dst_dir)
            _register_in_state(root, dst_name, source="local", description=description)

    return {
        "success": True,
        "source_name": src_name,
        "target_name": dst_name,
        "source": "local",
    }
