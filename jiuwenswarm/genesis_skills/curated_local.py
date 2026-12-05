"""Local curated skill marketplace catalog and one-click installer."""

from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path
from typing import Any

import yaml

from jiuwenswarm.common.utils import get_agent_skills_dir
from jiuwenswarm.genesis_skills.models import GenesisSkillError
from jiuwenswarm.server.runtime.skill.skill_manager import (
    ERROR_SKILL_ALREADY_EXISTS,
    SkillManager,
    SkillRpcError,
)

logger = logging.getLogger(__name__)

ENV_LOCAL_MARKETPLACE_DIR = "JIUWENSWARM_LOCAL_MARKETPLACE_DIR"
_CATALOG_FILENAME = "catalog.json"
_SKILL_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def get_curated_marketplace_root() -> Path:
    """Return the root directory of the bundled local curated marketplace."""
    override = os.environ.get(ENV_LOCAL_MARKETPLACE_DIR, "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return (Path(__file__).resolve().parent.parent / "resources" / "workpal_marketplace").resolve()


def _validate_skill_id(skill_id: str) -> str:
    cleaned = (skill_id or "").strip()
    if not cleaned or not _SKILL_ID_PATTERN.fullmatch(cleaned) or ".." in cleaned:
        raise GenesisSkillError(
            "INVALID_SKILL_ID",
            "无效的精选技能标识",
            http_status=400,
        )
    return cleaned


def _parse_frontmatter(skill_md: Path) -> dict[str, Any]:
    """Extract YAML frontmatter from SKILL.md without failing on malformed YAML."""
    try:
        text = skill_md.read_text(encoding="utf-8")
    except OSError:
        return {}
    if not text.startswith("---"):
        return {}
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}
    try:
        parsed = yaml.safe_load(parts[1])
    except Exception:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _parse_version_tuple(version: str) -> tuple[int, ...]:
    parts: list[int] = []
    for piece in str(version or "").split("."):
        match = re.match(r"^(\d+)", piece.strip())
        parts.append(int(match.group(1)) if match else 0)
    return tuple(parts) or (0,)


def _is_newer_version(candidate: str, installed: str) -> bool:
    if not candidate or not installed:
        return False
    return _parse_version_tuple(candidate) > _parse_version_tuple(installed)


def _resolve_entry_skill_dir(root: Path, entry: dict[str, Any]) -> Path | None:
    raw_id = str(entry.get("id") or "").strip()
    if not raw_id or not _SKILL_ID_PATTERN.fullmatch(raw_id) or ".." in raw_id:
        return None
    rel_path = str(entry.get("path") or f"skills/{raw_id}").strip()
    candidate = (root / rel_path).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        logger.warning("Skipping curated skill with out-of-root path: id=%s path=%s", raw_id, rel_path)
        return None
    if not (candidate / "SKILL.md").is_file():
        logger.warning("Skipping curated skill without SKILL.md: id=%s dir=%s", raw_id, candidate)
        return None
    return candidate


def _load_raw_catalog_entries(root: Path) -> list[tuple[dict[str, Any], Path]]:
    catalog_path = root / _CATALOG_FILENAME
    entries: list[dict[str, Any]] = []
    if catalog_path.is_file():
        try:
            payload = json.loads(catalog_path.read_text(encoding="utf-8"))
            raw_items = payload.get("items") if isinstance(payload, dict) else None
            if isinstance(raw_items, list):
                entries = [item for item in raw_items if isinstance(item, dict)]
        except (OSError, ValueError) as exc:
            logger.warning("Failed to parse curated catalog %s: %s", catalog_path, exc)

    resolved: list[tuple[dict[str, Any], Path]] = []
    seen_ids: set[str] = set()
    for entry in entries:
        skill_dir = _resolve_entry_skill_dir(root, entry)
        if skill_dir is None:
            continue
        skill_id = str(entry.get("id") or "").strip()
        if skill_id in seen_ids:
            continue
        seen_ids.add(skill_id)
        resolved.append((entry, skill_dir))
    return resolved


def _detect_local_install_status(
    skill_id: str,
    curated_version: str,
    skills_dir: Path,
) -> tuple[str, str | None]:
    installed_dir = skills_dir / skill_id
    if not installed_dir.exists() and not installed_dir.is_symlink():
        return "not_installed", None
    installed_md = installed_dir / "SKILL.md"
    installed_meta = _parse_frontmatter(installed_md) if installed_md.is_file() else {}
    installed_version = str(installed_meta.get("version") or "").strip() or None
    if installed_version and _is_newer_version(curated_version, installed_version):
        return "update_available", installed_version
    return "installed", installed_version


def _build_curated_item(
    entry: dict[str, Any],
    skill_dir: Path,
    skills_dir: Path,
) -> dict[str, Any]:
    skill_id = str(entry.get("id") or "").strip()
    frontmatter = _parse_frontmatter(skill_dir / "SKILL.md")

    display_name = str(
        entry.get("display_name")
        or frontmatter.get("display_name")
        or frontmatter.get("name")
        or skill_id
    ).strip()
    display_name_en = str(
        entry.get("display_name_en")
        or frontmatter.get("display_name_en")
        or display_name
    ).strip()
    description = str(
        entry.get("description")
        or frontmatter.get("description_cn")
        or frontmatter.get("description")
        or ""
    ).strip()
    description_en = str(
        entry.get("description_en")
        or frontmatter.get("description")
        or description
    ).strip()
    version = str(entry.get("version") or frontmatter.get("version") or "1.0.0").strip()
    category = str(entry.get("category") or "office-productivity").strip()
    raw_categories = entry.get("categories")
    categories = (
        [str(c).strip() for c in raw_categories if str(c).strip()]
        if isinstance(raw_categories, list)
        else []
    )
    if category and category not in categories:
        categories.insert(0, category)
    raw_tags = entry.get("tags")
    tags = [str(t).strip() for t in raw_tags if str(t).strip()] if isinstance(raw_tags, list) else []
    author = str(entry.get("author") or frontmatter.get("author") or "官方精选").strip()

    local_status, installed_version = _detect_local_install_status(skill_id, version, skills_dir)
    return {
        "id": skill_id,
        "name": skill_id,
        "display_name": display_name,
        "display_name_en": display_name_en,
        "description": description,
        "description_en": description_en,
        "version": version,
        "category": category,
        "categories": categories,
        "tags": tags,
        "author": author,
        "source": "curated_local",
        "local_status": local_status,
        "installed_version": installed_version,
    }


def list_curated_skills(
    *,
    keyword: str = "",
    category: str = "",
    marketplace_root: Path | None = None,
    skills_dir: Path | None = None,
) -> dict[str, Any]:
    """List bundled local curated skills with local installation state.

    Args:
        keyword: Optional case-insensitive filter matched against name, description, and tags.
        category: Optional marketplace category slug (``""`` or ``"all"`` returns all).
        marketplace_root: Optional override root directory for testing.
        skills_dir: Optional override installed skills directory for testing.

    Returns:
        A catalog payload dictionary containing ``items`` and ``total``.
    """
    root = (marketplace_root or get_curated_marketplace_root()).resolve()
    target_skills_dir = (skills_dir or get_agent_skills_dir()).resolve()

    kw = (keyword or "").strip().lower()
    cat = (category or "").strip().lower()

    items: list[dict[str, Any]] = []
    for entry, skill_dir in _load_raw_catalog_entries(root):
        item = _build_curated_item(entry, skill_dir, target_skills_dir)
        if cat and cat != "all":
            item_cats = {c.lower() for c in item["categories"]}
            if cat not in item_cats:
                continue
        if kw:
            haystack = " ".join(
                [
                    item["id"],
                    item["display_name"],
                    item["display_name_en"],
                    item["description"],
                    item["description_en"],
                    *item["tags"],
                ]
            ).lower()
            if kw not in haystack:
                continue
        items.append(item)

    return {
        "source": "curated_local",
        "items": items,
        "total": len(items),
    }


def get_curated_skill_detail(
    skill_id: str,
    *,
    marketplace_root: Path | None = None,
    skills_dir: Path | None = None,
) -> dict[str, Any]:
    """Return metadata and Markdown documentation for a single curated skill."""
    validated_id = _validate_skill_id(skill_id)
    root = (marketplace_root or get_curated_marketplace_root()).resolve()
    target_skills_dir = (skills_dir or get_agent_skills_dir()).resolve()

    for entry, skill_dir in _load_raw_catalog_entries(root):
        if str(entry.get("id") or "").strip() != validated_id:
            continue
        item = _build_curated_item(entry, skill_dir, target_skills_dir)
        skill_md_path = skill_dir / "SKILL.md"
        readme_path = skill_dir / "README.md"
        skill_markdown = skill_md_path.read_text(encoding="utf-8", errors="replace")
        readme_markdown = (
            readme_path.read_text(encoding="utf-8", errors="replace")
            if readme_path.is_file()
            else skill_markdown
        )
        file_count = sum(1 for p in skill_dir.rglob("*") if p.is_file())
        return {
            **item,
            "file_count": file_count,
            "skill_markdown": skill_markdown,
            "readme_markdown": readme_markdown,
        }

    raise GenesisSkillError(
        "CURATED_SKILL_NOT_FOUND",
        f"未找到本地精选技能: {validated_id}",
        http_status=404,
    )


def install_curated_skill(
    skill_id: str,
    *,
    force: bool = False,
    marketplace_root: Path | None = None,
    workspace_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Install or upgrade a bundled local curated skill into the user workspace.

    Args:
        skill_id: Curated skill identifier from ``catalog.json``.
        force: Whether to overwrite an already-installed skill of the same name.
        marketplace_root: Optional override root directory for testing.
        workspace_dir: Optional override workspace directory for testing.

    Returns:
        Installation result payload containing ``success``, ``action``, and ``skill``.
    """
    validated_id = _validate_skill_id(skill_id)
    root = (marketplace_root or get_curated_marketplace_root()).resolve()

    matched_entry: dict[str, Any] | None = None
    matched_dir: Path | None = None
    for entry, skill_dir in _load_raw_catalog_entries(root):
        if str(entry.get("id") or "").strip() == validated_id:
            matched_entry = entry
            matched_dir = skill_dir
            break

    if matched_entry is None or matched_dir is None:
        raise GenesisSkillError(
            "CURATED_SKILL_NOT_FOUND",
            f"未找到本地精选技能: {validated_id}",
            http_status=404,
        )

    resolved_workspace = (
        str(Path(workspace_dir).expanduser().resolve())
        if workspace_dir is not None
        else None
    )
    manager = SkillManager(workspace_dir=resolved_workspace)
    existed_before = (manager._skills_dir / validated_id).exists()

    try:
        install_result = manager._install_imported_skill_dir(
            matched_dir,
            force=force,
            origin=f"curated-local:{validated_id}",
            conflict_code=ERROR_SKILL_ALREADY_EXISTS,
        )
    except SkillRpcError as exc:
        if exc.code == ERROR_SKILL_ALREADY_EXISTS:
            raise GenesisSkillError(
                "SKILL_ALREADY_EXISTS",
                f"技能「{validated_id}」已安装",
                http_status=409,
            ) from exc
        raise GenesisSkillError(
            exc.code or "INSTALL_FAILED",
            exc.detail or f"安装精选技能失败: {validated_id}",
            http_status=400,
        ) from exc

    item = _build_curated_item(matched_entry, matched_dir, manager._skills_dir)
    action = "upgraded" if existed_before else "installed"
    logger.info(
        "[CuratedSkills] %s skill=%s version=%s dest=%s",
        action,
        validated_id,
        item["version"],
        manager._skills_dir / validated_id,
    )
    return {
        "success": True,
        "action": action,
        "skill_id": validated_id,
        "version": item["version"],
        "item": item,
        "skill": install_result.get("skill"),
    }
