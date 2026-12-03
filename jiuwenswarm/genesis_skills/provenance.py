"""Local provenance storage and read-only identification for Genesis Platform skills."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from jiuwenswarm.common.utils import get_agent_skills_dir
from jiuwenswarm.genesis_skills.models import GenesisSkillProvenance
from jiuwenswarm.server.runtime.skill.archive_store import (
    atomic_write_json,
    compute_content_checksum,
)

logger = logging.getLogger(__name__)

GENESIS_SKILL_SOURCE = "genesis-platform"
GENESIS_SKILL_PROVENANCE_RELPATH = ".archive/genesis-provenance.json"


def provenance_path(skill_dir: Path) -> Path:
    """Return the path to a skill's Genesis provenance file."""
    return skill_dir / GENESIS_SKILL_PROVENANCE_RELPATH


def read_genesis_provenance(skill_dir: Path | None) -> GenesisSkillProvenance | None:
    """Read and parse Genesis provenance for a local skill directory."""
    if skill_dir is None or not skill_dir.is_dir():
        return None
    path = provenance_path(skill_dir)
    if not path.is_file() or path.is_symlink():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return GenesisSkillProvenance.from_dict(raw)


def is_genesis_managed_skill(skill_dir: Path | None) -> bool:
    """Return True if a local skill directory is managed by Genesis Platform."""
    if skill_dir is None or not skill_dir.is_dir():
        return False
    path = provenance_path(skill_dir)
    if not path.exists() or path.is_symlink():
        return False
    # Treat even a corrupted genesis-provenance.json as managed so tampering cannot unlock writes.
    return path.is_file()


def write_genesis_provenance(skill_dir: Path, record: GenesisSkillProvenance) -> None:
    """Atomically write Genesis provenance inside the skill's .archive directory."""
    target = provenance_path(skill_dir)
    target.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(target, record.to_dict())


def verify_local_content_integrity(skill_dir: Path, provenance: GenesisSkillProvenance) -> bool:
    """Check whether the local directory content still matches the recorded checksum."""
    if not skill_dir.is_dir() or skill_dir.is_symlink():
        return False
    if any(item.is_symlink() for item in skill_dir.rglob("*")):
        return False
    if not provenance.content_sha256:
        return False
    try:
        actual = compute_content_checksum(skill_dir)
    except Exception:
        return False
    return actual == provenance.content_sha256


def list_installed_genesis_skills(skills_dir: Path | None = None) -> dict[str, GenesisSkillProvenance | None]:
    """Scan skills_dir and map local skill names to parsed provenance (None if corrupt)."""
    root = Path(skills_dir) if skills_dir is not None else get_agent_skills_dir()
    if not root.is_dir():
        return {}
    found: dict[str, GenesisSkillProvenance | None] = {}
    try:
        entries = sorted(root.iterdir(), key=lambda item: item.name)
    except OSError:
        return {}
    for entry in entries:
        if entry.name.startswith(".") or not entry.is_dir() or entry.is_symlink():
            continue
        if is_genesis_managed_skill(entry):
            found[entry.name] = read_genesis_provenance(entry)
    return found


def find_installed_by_resource(
    resource_id: str,
    *,
    platform_base_url: str,
    org_id: str,
    skills_dir: Path | None = None,
) -> tuple[str, GenesisSkillProvenance] | None:
    """Locate an already-installed local skill matching (platform, org, resource_id)."""
    norm_base = platform_base_url.strip().rstrip("/")
    for local_name, prov in list_installed_genesis_skills(skills_dir).items():
        if prov is None:
            continue
        if (
            prov.resource_id == resource_id
            and prov.platform_base_url == norm_base
            and prov.org_id == org_id
        ):
            return local_name, prov
    return None


def summarize_local_provenance(
    local_name: str,
    prov: GenesisSkillProvenance | None,
) -> dict[str, Any]:
    """Build a frontend-safe provenance summary."""
    if prov is None:
        return {
            "local_name": local_name,
            "corrupt": True,
            "source": GENESIS_SKILL_SOURCE,
        }
    return {
        "local_name": local_name,
        "corrupt": False,
        "source": GENESIS_SKILL_SOURCE,
        "org_id": prov.org_id,
        "org_name": prov.org_name,
        "resource_id": prov.resource_id,
        "catalog_key": prov.catalog_key,
        "display_name": prov.display_name,
        "version_id": prov.version_id,
        "version_number": prov.version_number,
        "version_label": prov.version_label,
        "artifact_sha256": prov.artifact_sha256,
        "content_kind": prov.content_kind,
        "installed_at": prov.installed_at,
    }
