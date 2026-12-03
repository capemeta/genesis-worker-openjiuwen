"""HTTP router for /api/genesis/skills/* endpoints."""

from __future__ import annotations

import json
import logging
from typing import Any
from urllib.parse import ParseResult, parse_qs, unquote
from uuid import UUID

from jiuwenswarm.common.utils import get_agent_skills_dir
from jiuwenswarm.genesis_auth.config import load_genesis_auth_config
from jiuwenswarm.genesis_skills.admission import (
    get_installed_genesis_status,
    verify_installed_skills_sync,
)
from jiuwenswarm.genesis_skills.client import GenesisSkillClient, get_genesis_skill_client
from jiuwenswarm.genesis_skills.curated_local import (
    get_curated_skill_detail,
    install_curated_skill,
    list_curated_skills,
)
from jiuwenswarm.genesis_skills.installer import (
    fork_genesis_skill_to_local,
    install_or_upgrade_genesis_skill,
)
from jiuwenswarm.genesis_skills.models import GenesisSkillError
from jiuwenswarm.genesis_skills.provenance import (
    is_genesis_managed_skill,
    list_installed_genesis_skills,
)

logger = logging.getLogger(__name__)

SKILLS_PREFIX = "/api/genesis/skills"
_MAX_BODY_BYTES = 256 * 1024


def _require_uuid(raw: str, field_name: str) -> str:
    text = (raw or "").strip()
    try:
        return str(UUID(text))
    except (ValueError, TypeError) as exc:
        raise GenesisSkillError(
            "INVALID_PARAMS",
            f"参数 {field_name} 必须是有效的 UUID",
            http_status=400,
        ) from exc


def _write_json(handler: Any, status: int, payload: dict[str, Any]) -> None:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Content-Length", str(len(data)))
    handler.end_headers()
    if getattr(handler, "command", "GET") != "HEAD":
        handler.wfile.write(data)


def _read_json_body(handler: Any) -> dict[str, Any]:
    raw_len = handler.headers.get("Content-Length", "0")
    try:
        length = int(raw_len)
    except ValueError:
        return {}
    if length <= 0:
        return {}
    if length > _MAX_BODY_BYTES:
        raise GenesisSkillError("PAYLOAD_TOO_LARGE", "请求体过大", http_status=413)
    raw = handler.rfile.read(length)
    try:
        parsed = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise GenesisSkillError("INVALID_JSON", "请求体不是合法 JSON", http_status=400) from exc
    if not isinstance(parsed, dict):
        raise GenesisSkillError("INVALID_JSON", "请求体必须是 JSON 对象", http_status=400)
    return parsed


def _enrich_catalog_with_local_status(catalog: dict[str, Any]) -> dict[str, Any]:
    """Attach local installation/upgrade/conflict state to each S-1 catalog item."""
    items = catalog.get("items")
    if not isinstance(items, list) or not items:
        return catalog
    skills_dir = get_agent_skills_dir()
    installed_map = list_installed_genesis_skills(skills_dir)
    configured_base = load_genesis_auth_config().platform_base_url.strip().rstrip("/")
    by_resource = {
        (prov.platform_base_url, prov.org_id, prov.resource_id): (local_name, prov)
        for local_name, prov in installed_map.items()
        if prov is not None
    }
    org_id = str(catalog.get("org_id") or "")
    enriched: list[dict[str, Any]] = []
    for raw in items:
        if not isinstance(raw, dict):
            continue
        item = dict(raw)
        resource_id = str(item.get("resource_id") or "")
        catalog_key = str(item.get("catalog_key") or "")
        version_id = str(item.get("version_id") or "")
        checksum = str(item.get("checksum_sha256") or "").lower()
        installable = bool(item.get("installable", True))

        local_status = "not_installed"
        installed_version_label: str | None = None
        local_name: str | None = None
        conflict_org_name: str | None = None

        matched = by_resource.get((configured_base, org_id, resource_id))
        if matched is not None:
            local_name, prov = matched
            installed_version_label = prov.version_label
            if prov.version_id == version_id and prov.artifact_sha256 == checksum:
                local_status = "installed"
            else:
                local_status = "update_available" if installable else "unsupported"
        elif not installable:
            local_status = "unsupported"
        elif catalog_key:
            candidate = skills_dir / catalog_key
            if candidate.exists() or candidate.is_symlink():
                if is_genesis_managed_skill(candidate):
                    other = installed_map.get(catalog_key)
                    local_status = "conflict_foreign_org"
                    conflict_org_name = other.org_name if other else None
                else:
                    local_status = "conflict"

        item["local_status"] = local_status
        item["installed_version_label"] = installed_version_label
        item["local_name"] = local_name
        if conflict_org_name:
            item["conflict_org_name"] = conflict_org_name
        enriched.append(item)

    return {**catalog, "items": enriched}


def dispatch_genesis_skills_request(
    handler: Any,
    parsed: ParseResult,
    *,
    skill_client: GenesisSkillClient | None = None,
) -> bool:
    """Dispatch /api/genesis/skills/* requests."""
    path = parsed.path.rstrip("/") or "/"
    if path != SKILLS_PREFIX and not path.startswith(f"{SKILLS_PREFIX}/"):
        return False

    method = getattr(handler, "command", "GET").upper()
    subpath = path[len(SKILLS_PREFIX):] or "/"

    try:
        # Local bundled curated marketplace endpoints (offline-ready, no login required)
        if method == "GET" and subpath == "/curated/catalog":
            qs = parse_qs(parsed.query)
            keyword = (qs.get("keyword") or [""])[0]
            category = (qs.get("category") or [""])[0]
            _write_json(handler, 200, list_curated_skills(keyword=keyword, category=category))
            return True

        if method == "GET" and subpath.startswith("/curated/") and not subpath.endswith("/install"):
            raw_skill_id = unquote(subpath[len("/curated/"):]).strip("/")
            if not raw_skill_id or "/" in raw_skill_id:
                raise GenesisSkillError("INVALID_SKILL_ID", "无效的精选技能标识", http_status=400)
            _write_json(handler, 200, get_curated_skill_detail(raw_skill_id))
            return True

        if method == "POST" and subpath.startswith("/curated/") and subpath.endswith("/install"):
            middle = subpath[len("/curated/") : -len("/install")].strip("/")
            raw_skill_id = unquote(middle).strip("/")
            if not raw_skill_id or "/" in raw_skill_id:
                raise GenesisSkillError("INVALID_SKILL_ID", "无效的精选技能标识", http_status=400)
            body = _read_json_body(handler)
            force = bool(body.get("force", False))
            _write_json(handler, 200, install_curated_skill(raw_skill_id, force=force))
            return True

        client = skill_client if skill_client is not None else get_genesis_skill_client()

        if method == "GET" and subpath == "/catalog":
            qs = parse_qs(parsed.query)
            keyword = (qs.get("keyword") or [""])[0]
            category = (qs.get("category") or [""])[0]
            force_refresh = (qs.get("force_refresh") or ["false"])[0].lower() in {"1", "true", "yes"}
            page = int((qs.get("page") or ["1"])[0] or 1)
            page_size = int((qs.get("page_size") or ["50"])[0] or 50)
            catalog = client.get_catalog(
                keyword=keyword,
                category=category,
                force_refresh=force_refresh,
                page=page,
                page_size=page_size,
            )
            _write_json(handler, 200, _enrich_catalog_with_local_status(catalog))
            return True

        if method == "GET" and subpath.startswith("/catalog/"):
            raw_resource_id = unquote(subpath[len("/catalog/"):]).strip("/")
            if not raw_resource_id or "/" in raw_resource_id:
                raise GenesisSkillError("INVALID_RESOURCE_ID", "无效的技能资源 ID", http_status=400)
            resource_id = _require_uuid(raw_resource_id, "resource_id")
            detail = client.get_skill_detail(resource_id)
            _write_json(handler, 200, detail)
            return True

        if method == "POST" and subpath == "/install":
            body = _read_json_body(handler)
            resource_id = _require_uuid(str(body.get("resource_id") or ""), "resource_id")
            version_id = _require_uuid(str(body.get("version_id") or ""), "version_id")
            result = install_or_upgrade_genesis_skill(resource_id, version_id, skill_client=client)
            _write_json(handler, 200, result)
            return True

        if method == "POST" and subpath == "/verify":
            reconciled = verify_installed_skills_sync(only_enabled=False, skill_client=client)
            status_payload = get_installed_genesis_status()
            _write_json(
                handler,
                200,
                {
                    "success": True,
                    "checked_count": reconciled.checked_count,
                    "blocked_count": len(reconciled.blocked_skills),
                    "allowed_count": len(reconciled.allowed_skills),
                    **status_payload,
                },
            )
            return True

        if method == "GET" and subpath == "/installed-status":
            _write_json(handler, 200, get_installed_genesis_status())
            return True

        if method == "POST" and subpath.endswith("/fork-local"):
            middle = subpath[1 : -len("/fork-local")]
            local_name = unquote(middle).strip("/")
            if not local_name or "/" in local_name:
                raise GenesisSkillError("INVALID_SKILL_NAME", "无效的技能名称", http_status=400)
            body = _read_json_body(handler)
            target_name = str(body.get("target_name") or "").strip()
            result = fork_genesis_skill_to_local(local_name, target_name)
            _write_json(handler, 200, result)
            return True

        _write_json(handler, 404, {"error": {"code": "NOT_FOUND", "message": "未找到对应的企业技能接口"}})
        return True
    except GenesisSkillError as exc:
        _write_json(handler, exc.http_status, {"error": exc.to_dict()})
        return True
    except ValueError as exc:
        _write_json(handler, 400, {"error": {"code": "INVALID_PARAMS", "message": str(exc)}})
        return True
    except Exception as exc:
        logger.exception("Unhandled error in /api/genesis/skills: %s", exc)
        _write_json(
            handler,
            500,
            {"error": {"code": "INTERNAL_ERROR", "message": "处理企业技能请求时发生内部错误"}},
        )
        return True
