"""Unit tests for local curated skill marketplace catalog, installer, and router."""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import pytest

from jiuwenswarm.genesis_skills.curated_local import (
    get_curated_marketplace_root,
    get_curated_skill_detail,
    install_curated_skill,
    list_curated_skills,
)
from jiuwenswarm.genesis_skills.models import GenesisSkillError
from jiuwenswarm.genesis_skills.router import dispatch_genesis_skills_request


class _FakeHandler:
    """Minimal HTTP handler stub for testing dispatch_genesis_skills_request."""

    def __init__(self, method: str = "GET", body: dict[str, Any] | None = None) -> None:
        self.command = method
        raw = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else b""
        self.headers = {"Content-Length": str(len(raw))}
        self.rfile = io.BytesIO(raw)
        self.wfile = io.BytesIO()
        self.status_code: int | None = None
        self.response_headers: dict[str, str] = {}

    def send_response(self, status: int) -> None:
        self.status_code = status

    def send_header(self, key: str, value: str) -> None:
        self.response_headers[key] = value

    def end_headers(self) -> None:
        return None

    def json_payload(self) -> dict[str, Any]:
        return json.loads(self.wfile.getvalue().decode("utf-8"))


def test_bundled_curated_catalog_contains_official_doc_writer(tmp_path: Path) -> None:
    root = get_curated_marketplace_root()
    assert (root / "catalog.json").is_file()

    catalog = list_curated_skills(skills_dir=tmp_path / "skills")
    assert catalog["source"] == "curated_local"
    assert catalog["total"] >= 1
    ids = [item["id"] for item in catalog["items"]]
    assert "official-doc-writer" in ids

    doc_skill = next(item for item in catalog["items"] if item["id"] == "official-doc-writer")
    assert doc_skill["display_name"] == "公文写作"
    assert doc_skill["version"] == "1.0.0"
    assert doc_skill["local_status"] == "not_installed"


def test_curated_catalog_filters_by_category_and_keyword(tmp_path: Path) -> None:
    skills_dir = tmp_path / "skills"

    by_office = list_curated_skills(category="office-productivity", skills_dir=skills_dir)
    assert any(item["id"] == "official-doc-writer" for item in by_office["items"])

    by_unrelated = list_curated_skills(category="finance-wealth", skills_dir=skills_dir)
    assert all(item["id"] != "official-doc-writer" for item in by_unrelated["items"])

    by_keyword = list_curated_skills(keyword="红头文件", skills_dir=skills_dir)
    assert [item["id"] for item in by_keyword["items"]] == ["official-doc-writer"]

    by_miss = list_curated_skills(keyword="nonexistent-xyz-999", skills_dir=skills_dir)
    assert by_miss["items"] == []


def test_curated_skill_detail_and_not_found(tmp_path: Path) -> None:
    detail = get_curated_skill_detail("official-doc-writer", skills_dir=tmp_path / "skills")
    assert detail["id"] == "official-doc-writer"
    assert detail["file_count"] >= 50
    assert "公文写作" in detail["skill_markdown"]
    assert "README" not in detail["display_name"]

    with pytest.raises(GenesisSkillError) as not_found:
        get_curated_skill_detail("does-not-exist", skills_dir=tmp_path / "skills")
    assert not_found.value.http_status == 404

    with pytest.raises(GenesisSkillError) as bad_id:
        get_curated_skill_detail("../escape", skills_dir=tmp_path / "skills")
    assert bad_id.value.http_status == 400


def test_install_curated_skill_and_upgrade_lifecycle(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    skills_dir = workspace / "skills"

    first = install_curated_skill("official-doc-writer", workspace_dir=workspace)
    assert first["success"] is True
    assert first["action"] == "installed"
    assert first["item"]["local_status"] == "installed"
    assert (skills_dir / "official-doc-writer" / "SKILL.md").is_file()
    assert (skills_dir / "official-doc-writer" / "scripts" / "format_document.py").is_file()

    catalog_after = list_curated_skills(skills_dir=skills_dir)
    doc_skill = next(item for item in catalog_after["items"] if item["id"] == "official-doc-writer")
    assert doc_skill["local_status"] == "installed"
    assert doc_skill["installed_version"] == "1.0.0"

    with pytest.raises(GenesisSkillError) as conflict:
        install_curated_skill("official-doc-writer", force=False, workspace_dir=workspace)
    assert conflict.value.http_status == 409
    assert conflict.value.code == "SKILL_ALREADY_EXISTS"

    # Simulate an older installed version and verify update_available detection + forced upgrade
    installed_md = skills_dir / "official-doc-writer" / "SKILL.md"
    installed_md.write_text(
        installed_md.read_text(encoding="utf-8").replace('version: "1.0.0"', 'version: "0.9.0"'),
        encoding="utf-8",
    )
    catalog_old = list_curated_skills(skills_dir=skills_dir)
    old_item = next(item for item in catalog_old["items"] if item["id"] == "official-doc-writer")
    assert old_item["local_status"] == "update_available"
    assert old_item["installed_version"] == "0.9.0"

    upgraded = install_curated_skill("official-doc-writer", force=True, workspace_dir=workspace)
    assert upgraded["success"] is True
    assert upgraded["action"] == "upgraded"
    assert upgraded["item"]["local_status"] == "installed"


def test_curated_catalog_skips_path_traversal_entries(tmp_path: Path) -> None:
    market_root = tmp_path / "market"
    market_root.mkdir()
    outside = tmp_path / "outside_skill"
    outside.mkdir()
    (outside / "SKILL.md").write_text("---\nname: outside\ndescription: bad\n---\n", encoding="utf-8")

    (market_root / "catalog.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "items": [
                    {"id": "escape-skill", "path": "../outside_skill"},
                ],
            }
        ),
        encoding="utf-8",
    )
    catalog = list_curated_skills(marketplace_root=market_root, skills_dir=tmp_path / "skills")
    assert catalog["items"] == []


def test_router_serves_curated_endpoints_without_login(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    skills_dir = workspace / "skills"
    skills_dir.mkdir(parents=True)

    monkeypatch.setattr(
        "jiuwenswarm.genesis_skills.curated_local.get_agent_skills_dir",
        lambda: skills_dir,
    )
    monkeypatch.setattr(
        "jiuwenswarm.genesis_skills.router.install_curated_skill",
        lambda skill_id, force=False: install_curated_skill(
            skill_id, force=force, workspace_dir=workspace
        ),
    )

    h_list = _FakeHandler("GET")
    handled = dispatch_genesis_skills_request(
        h_list,
        urlparse("/api/genesis/skills/curated/catalog"),
        skill_client=None,
    )
    assert handled is True
    assert h_list.status_code == 200
    assert any(item["id"] == "official-doc-writer" for item in h_list.json_payload()["items"])

    h_detail = _FakeHandler("GET")
    handled = dispatch_genesis_skills_request(
        h_detail,
        urlparse("/api/genesis/skills/curated/official-doc-writer"),
        skill_client=None,
    )
    assert handled is True
    assert h_detail.status_code == 200
    assert h_detail.json_payload()["id"] == "official-doc-writer"

    h_install = _FakeHandler("POST", {"force": False})
    handled = dispatch_genesis_skills_request(
        h_install,
        urlparse("/api/genesis/skills/curated/official-doc-writer/install"),
        skill_client=None,
    )
    assert handled is True
    assert h_install.status_code == 200
    assert h_install.json_payload()["action"] == "installed"
    assert (skills_dir / "official-doc-writer" / "SKILL.md").is_file()
