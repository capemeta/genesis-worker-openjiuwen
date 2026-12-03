"""Unit tests for Genesis Office Wave-1 local open/reveal APIs and builtin office skills."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from jiuwenswarm.common import utils
from jiuwenswarm.genesis_library.storage import (
    LibraryError,
    open_in_default_app,
    reveal_in_explorer,
)


def test_open_in_default_app_blocks_executables(tmp_path: Path) -> None:
    lib_root = tmp_path / "library"
    lib_root.mkdir()
    script = lib_root / "run.bat"
    script.write_text("@echo off\n", encoding="utf-8")

    with pytest.raises(LibraryError) as exc_info:
        open_in_default_app("library", "run.bat", root=lib_root)

    assert exc_info.value.status_code == 403
    assert exc_info.value.code == "EXECUTABLE_OPEN_BLOCKED"


def test_open_in_default_app_launches_valid_office_document(tmp_path: Path) -> None:
    lib_root = tmp_path / "library"
    lib_root.mkdir()
    doc = lib_root / "report.pptx"
    doc.write_bytes(b"fake-pptx-bytes")

    with (
        patch("jiuwenswarm.genesis_library.storage.sys.platform", "win32"),
        patch("jiuwenswarm.genesis_library.storage.os.startfile", create=True) as mock_start,
    ):
        res = open_in_default_app("library", "report.pptx", root=lib_root)

    assert res["ok"] is True
    assert Path(res["path"]) == doc.resolve()
    mock_start.assert_called_once_with(str(doc.resolve()))


def test_open_in_default_app_allows_host_approved_project_artifact(tmp_path: Path) -> None:
    project_dir = tmp_path / "external_project"
    project_dir.mkdir()
    sheet = project_dir / "summary.xlsx"
    sheet.write_bytes(b"fake-xlsx-bytes")

    with pytest.raises(LibraryError) as forbidden:
        open_in_default_app("artifact", str(sheet), root=tmp_path / "lib")
    assert forbidden.value.status_code == 403
    assert forbidden.value.code == "ARTIFACT_FORBIDDEN"

    with (
        patch("jiuwenswarm.genesis_library.storage.sys.platform", "linux"),
        patch("jiuwenswarm.genesis_library.storage.subprocess.Popen") as mock_popen,
    ):
        res = open_in_default_app(
            "artifact",
            str(sheet),
            root=tmp_path / "lib",
            allow_path_predicate=lambda p: p.is_relative_to(project_dir.resolve()),
        )

    assert res["ok"] is True
    mock_popen.assert_called_once_with(["xdg-open", str(sheet.resolve())])


def test_reveal_in_explorer_selects_artifact_file_on_windows(tmp_path: Path) -> None:
    project_dir = tmp_path / "project"
    project_dir.mkdir()
    docx = project_dir / "minutes.docx"
    docx.write_bytes(b"fake-docx-bytes")

    with (
        patch("jiuwenswarm.genesis_library.storage.sys.platform", "win32"),
        patch("jiuwenswarm.genesis_library.storage.subprocess.Popen") as mock_popen,
    ):
        res = reveal_in_explorer(
            "artifact",
            str(docx),
            root=tmp_path / "lib",
            allow_path_predicate=lambda p: p.is_relative_to(project_dir.resolve()),
        )

    assert res["ok"] is True
    mock_popen.assert_called_once_with(["explorer", f"/select,{docx.resolve()}"])


def test_office_skill_suite_registered_in_builtin_catalog() -> None:
    builtin_root = utils.get_builtin_skills_dir() / "workswarm-builtin"
    catalog_text = (builtin_root / "references" / "catalog.md").read_text(encoding="utf-8")
    skill_md_text = (builtin_root / "SKILL.md").read_text(encoding="utf-8")

    expected_office_skills = (
        "pptx-generator",
        "xlsx",
        "docx-pro",
        "weekly-report",
        "meeting-minutes",
        "batch-file-organizer",
    )
    for slug in expected_office_skills:
        skill_file = builtin_root / "references" / "capabilities" / slug / "SKILL.md"
        assert skill_file.is_file(), f"Missing builtin office skill: {slug}"
        assert f"capabilities/{slug}/SKILL.md" in catalog_text
        assert f"{slug}（" in skill_md_text
