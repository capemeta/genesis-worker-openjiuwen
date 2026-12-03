"""Unit tests for the standalone genesis_library backend package."""

from __future__ import annotations

import base64
import io
import json
import sqlite3
from pathlib import Path
from urllib.parse import urlparse

import pytest

from jiuwenswarm.genesis_library.artifact_scanner import (
    clear_scanner_cache,
    scan_all_artifacts,
)
from jiuwenswarm.genesis_library.attach_bridge import prepare_attachments
from jiuwenswarm.genesis_library.colleague_scanner import (
    dispatch_to_colleague,
    list_colleagues,
    scan_colleague_artifacts,
)
from jiuwenswarm.genesis_library.router import dispatch_genesis_library_request
from jiuwenswarm.genesis_library.storage import (
    LibraryError,
    archive_artifact,
    create_folder,
    create_text_file,
    get_tree,
    list_entries,
    move_entries,
    move_to_trash,
    purge_trash,
    read_text_content,
    rename_entry,
    restore_from_trash,
    save_uploaded_file,
    set_item_category,
    toggle_favorite,
    write_text_content,
)


def test_folder_and_file_crud_and_security(tmp_path: Path) -> None:
    lib_root = tmp_path / "library"
    lib_root.mkdir()

    folder = create_folder("", "调研报告", root=lib_root)
    assert folder["path"] == "调研报告"
    assert folder["is_dir"] is True

    doc = create_text_file("调研报告", "市场分析", "# 市场分析\nhello", root=lib_root)
    assert doc["name"] == "市场分析.md"
    assert doc["path"] == "调研报告/市场分析.md"
    assert doc["editable"] is True

    # Collision deduplication on upload.
    up1 = save_uploaded_file("调研报告", "notes.txt", b"first", root=lib_root)
    up2 = save_uploaded_file("调研报告", "notes.txt", b"second", root=lib_root)
    assert up1["name"] == "notes.txt"
    assert up2["name"] == "notes (1).txt"

    # Inline text read/write.
    loaded = read_text_content("library", doc["path"], root=lib_root)
    assert "市场分析" in loaded["content"]
    updated = write_text_content(doc["path"], "# 更新后的标题", root=lib_root)
    assert updated["size"] > 0
    assert read_text_content("library", doc["path"], root=lib_root)["content"] == "# 更新后的标题"

    # Path traversal and reserved names must be rejected.
    with pytest.raises(LibraryError) as exc_info:
        create_folder("..", "evil", root=lib_root)
    assert exc_info.value.status_code == 400

    with pytest.raises(LibraryError) as exc_info2:
        create_folder("", "CON", root=lib_root)
    assert exc_info2.value.status_code == 400

    tree = get_tree(root=lib_root)
    assert tree["stats"]["total_files"] == 3
    assert len(tree["folders"]) == 1
    assert tree["folders"][0]["name"] == "调研报告"


def test_rename_move_favorites_and_trash_restore(tmp_path: Path) -> None:
    lib_root = tmp_path / "library"
    lib_root.mkdir()

    create_folder("", "A", root=lib_root)
    create_folder("", "B", root=lib_root)
    doc = create_text_file("A", "plan.md", "v1", root=lib_root)

    toggle_favorite(doc["key"], True, source="library", path=doc["path"], name=doc["name"], root=lib_root)
    favs = list_entries(view="favorites", root=lib_root)["items"]
    assert len(favs) == 1
    assert favs[0]["path"] == "A/plan.md"

    renamed = rename_entry("A/plan.md", "plan_v2.md", root=lib_root)
    assert renamed["path"] == "A/plan_v2.md"
    assert renamed["is_favorite"] is True

    moved = move_entries(["A/plan_v2.md"], "B", root=lib_root)
    assert len(moved) == 1
    assert moved[0]["path"] == "B/plan_v2.md"
    assert moved[0]["is_favorite"] is True

    # Cannot move folder into itself.
    create_folder("B", "Sub", root=lib_root)
    with pytest.raises(LibraryError) as exc_info:
        move_entries(["B"], "B/Sub", root=lib_root)
    assert exc_info.value.code == "INVALID_MOVE"

    # Trash and restore.
    trashed = move_to_trash(["B/plan_v2.md"], root=lib_root)
    assert len(trashed) == 1
    assert not (lib_root / "B" / "plan_v2.md").exists()
    assert len(list_entries(view="trash", root=lib_root)["items"]) == 1

    restored = restore_from_trash([trashed[0]["trash_id"]], root=lib_root)
    assert len(restored) == 1
    assert (lib_root / "B" / "plan_v2.md").exists()

    # Trash again and permanently purge.
    trashed2 = move_to_trash(["B/plan_v2.md"], root=lib_root)
    res = purge_trash(trash_id=trashed2[0]["trash_id"], root=lib_root)
    assert res["removed"] == 1
    assert len(list_entries(view="trash", root=lib_root)["items"]) == 0


def test_artifact_scanner_and_archive_provenance(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clear_scanner_cache()
    profile_root = tmp_path / "profile"
    sessions_dir = profile_root / "agent" / "sessions"
    teams_dir = profile_root / ".agent_teams"
    lib_root = profile_root / "library"
    lib_root.mkdir(parents=True)

    monkeypatch.setattr("jiuwenswarm.genesis_library.storage.get_profile_data_dir", lambda: profile_root)
    monkeypatch.setattr("jiuwenswarm.genesis_library.storage.get_workspace_root_dir", lambda: profile_root)
    monkeypatch.setattr("jiuwenswarm.genesis_library.storage.get_agent_sessions_dir", lambda: sessions_dir)
    monkeypatch.setattr("jiuwenswarm.genesis_library.storage.get_agent_teams_dir", lambda: teams_dir)
    monkeypatch.setattr("jiuwenswarm.genesis_library.storage.get_agent_workspace_dir", lambda: profile_root / "agent" / "workspace")

    # Create a realistic session with history.jsonl + session_assets.json + team artifact + noise.
    sdir = sessions_dir / "sess_001"
    sdir.mkdir(parents=True)
    report_file = sdir / "青禾咖啡经营简报.md"
    report_file.write_text("# 简报", encoding="utf-8")
    noise_file = sdir / "temp.tmp"
    noise_file.write_text("ignore", encoding="utf-8")
    chart_file = sdir / "trend.png"
    chart_file.write_bytes(b"\x89PNG\r\n\x1a\n")

    (sdir / "metadata.json").write_text(
        json.dumps({"title": "青禾咖啡2025经营简报", "project_name": "咖啡项目", "updated_at": 1733000000}),
        encoding="utf-8",
    )
    # Create an external project artifact outside profile/ (e.g., user's own project dir)
    external_dir = tmp_path / "external_project"
    external_dir.mkdir()
    external_img = external_dir / "hero.jpg"
    external_img.write_bytes(b"\xff\xd8\xff\xe0testjpg")

    (sdir / "history.jsonl").write_text(
        json.dumps(
            {
                "event": "chat.file_download",
                "timestamp": 1733000100,
                "payload": {
                    "files": [
                        {"name": report_file.name, "path": str(report_file)},
                        {"name": noise_file.name, "path": str(noise_file)},
                        {"name": "metadata.json", "path": str(sdir / "metadata.json")},
                        {"name": external_img.name, "path": str(external_img)},
                    ]
                },
            }
        )
        + "\n",
        encoding="utf-8",
    )
    (sdir / "session_assets.json").write_text(
        json.dumps(
            {
                "assets": [
                    {"asset_id": "a1", "source": "generated", "path": str(chart_file), "created_at": 1733000200},
                ]
            }
        ),
        encoding="utf-8",
    )

    scanned = scan_all_artifacts(
        sessions_dir=sessions_dir,
        teams_dir=teams_dir,
        library_root=lib_root,
    )
    # metadata.json & temp.tmp excluded; external_img included and readable!
    assert scanned["total_count"] == 3
    names = {i["name"] for i in scanned["items"]}
    assert "metadata.json" not in names
    assert "hero.jpg" in names
    from jiuwenswarm.genesis_library.storage import resolve_readable_file

    assert resolve_readable_file("artifact", str(external_img), root=lib_root) == external_img.resolve()

    # Starring an external task artifact hydrates cleanly in "favorites" view.
    hero_item = next(i for i in scanned["items"] if i["name"] == "hero.jpg")
    toggle_favorite(
        hero_item["key"],
        True,
        source="artifact",
        path=hero_item["path"],
        name=hero_item["name"],
        session_id="sess_001",
        session_title="青禾咖啡2025经营简报",
        root=lib_root,
    )
    fav_items = list_entries(view="favorites", root=lib_root)["items"]
    assert len(fav_items) == 1
    assert fav_items[0]["name"] == "hero.jpg"
    assert len(scanned["groups"]) == 1
    assert scanned["groups"][0]["title"] == "青禾咖啡2025经营简报"
    assert scanned["groups"][0]["project_name"] == "咖啡项目"

    # Category filter: document only returns the .md file.
    doc_only = scan_all_artifacts(
        category="document",
        sessions_dir=sessions_dir,
        teams_dir=teams_dir,
        library_root=lib_root,
    )
    assert doc_only["filtered_count"] == 1
    assert doc_only["items"][0]["name"] == "青禾咖啡经营简报.md"

    # Archive artifact into library and verify provenance + archived_rel_path flag.
    create_folder("", "经营报告", root=lib_root)
    archived = archive_artifact(
        source_path=str(report_file),
        target_dir="经营报告",
        session_id="sess_001",
        session_title="青禾咖啡2025经营简报",
        root=lib_root,
    )
    assert archived["path"] == "经营报告/青禾咖啡经营简报.md"
    assert archived["source_session_id"] == "sess_001"

    rescanned = scan_all_artifacts(
        sessions_dir=sessions_dir,
        teams_dir=teams_dir,
        library_root=lib_root,
    )
    md_item = next(i for i in rescanned["items"] if i["name"] == "青禾咖啡经营简报.md")
    assert md_item["archived_rel_path"] == "经营报告/青禾咖啡经营简报.md"


def test_prepare_attachments_files_and_folder_tiering(tmp_path: Path) -> None:
    lib_root = tmp_path / "library"
    lib_root.mkdir()

    create_folder("", "SmallDir", root=lib_root)
    create_text_file("SmallDir", "a.md", "alpha", root=lib_root)
    save_uploaded_file("SmallDir", "pic.png", b"\x89PNG\r\n\x1a\n1234", root=lib_root)

    # Direct file attach: image gets base64 populated automatically.
    res_files = prepare_attachments(
        items=[
            {"source": "library", "path": "SmallDir/a.md"},
            {"source": "library", "path": "SmallDir/pic.png"},
        ],
        root=lib_root,
    )
    assert res_files["mode"] == "files"
    assert len(res_files["picks"]) == 2
    img_pick = next(p for p in res_files["picks"] if p["kind"] == "image")
    assert base64.b64decode(img_pick["base64"]) == b"\x89PNG\r\n\x1a\n1234"

    # Small folder (<= 5 files, flat) attaches as direct picks.
    res_small_folder = prepare_attachments(folder_path="SmallDir", root=lib_root)
    assert res_small_folder["mode"] == "files"
    assert res_small_folder["file_count"] == 2

    # Large folder (> 5 files) switches to structured folder_context mode.
    create_folder("", "BigDir", root=lib_root)
    for idx in range(7):
        create_text_file("BigDir", f"doc_{idx}.md", f"content {idx}", root=lib_root)
    res_big_folder = prepare_attachments(folder_path="BigDir", root=lib_root)
    assert res_big_folder["mode"] == "folder_context"
    assert res_big_folder["file_count"] == 7
    assert "doc_0.md" in res_big_folder["context_text"]
    assert res_big_folder["picks"] == []


class _DummyHandler:
    def __init__(self, method: str, path: str, body: bytes = b"", headers: dict[str, str] | None = None) -> None:
        self.command = method
        self.path = path
        self.headers = dict(headers or {})
        if body and "Content-Length" not in self.headers:
            self.headers["Content-Length"] = str(len(body))
        self.rfile = io.BytesIO(body)
        self.wfile = io.BytesIO()
        self.status: int | None = None
        self.json_payload: dict | None = None

    def _write_json(self, status: int, payload: dict | None) -> None:
        self.status = status
        self.json_payload = payload


def test_router_csrf_and_endpoints(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("jiuwenswarm.genesis_library.storage.get_workspace_root_dir", lambda: tmp_path)

    # Cross-site POST is rejected.
    h_csrf = _DummyHandler(
        "POST",
        "/api/genesis/library/folders",
        body=json.dumps({"parent_path": "", "name": "Hack"}).encode(),
        headers={"Sec-Fetch-Site": "cross-site"},
    )
    assert dispatch_genesis_library_request(h_csrf, urlparse(h_csrf.path)) is True
    assert h_csrf.status == 403

    # Same-origin folder creation succeeds.
    h_ok = _DummyHandler(
        "POST",
        "/api/genesis/library/folders",
        body=json.dumps({"parent_path": "", "name": "Projects"}).encode(),
        headers={"Sec-Fetch-Site": "same-origin"},
    )
    assert dispatch_genesis_library_request(h_ok, urlparse(h_ok.path)) is True
    assert h_ok.status == 201
    assert h_ok.json_payload is not None
    assert h_ok.json_payload["item"]["name"] == "Projects"

    # Binary upload with X-File-Name succeeds.
    h_upload = _DummyHandler(
        "POST",
        "/api/genesis/library/upload?parent_path=Projects",
        body=b"hello binary upload",
        headers={
            "Sec-Fetch-Site": "same-origin",
            "X-File-Name": "%E6%B5%8B%E8%AF%95%E6%96%87%E6%A1%A3.txt",
            "Content-Type": "text/plain",
        },
    )
    assert dispatch_genesis_library_request(h_upload, urlparse(h_upload.path)) is True
    assert h_upload.status == 201
    assert h_upload.json_payload is not None
    assert h_upload.json_payload["item"]["name"] == "测试文档.txt"
    assert h_upload.json_payload["item"]["path"] == "Projects/测试文档.txt"

    # Unrelated route returns False.
    h_other = _DummyHandler("GET", "/api/other/route")
    assert dispatch_genesis_library_request(h_other, urlparse(h_other.path)) is False


def test_colleague_scanner_multidim_and_safe_dispatch(tmp_path: Path) -> None:
    jm_dir = tmp_path / "jiuwenmate"
    lib_root = tmp_path / "library"
    jm_dir.mkdir()
    lib_root.mkdir()

    # Build minimal read-only JiuwenMate agents.sqlite3 schema.
    db_path = jm_dir / "agents.sqlite3"
    conn = sqlite3.connect(db_path)
    conn.executescript(
        """
        CREATE TABLE colleagues (
            namespace_id TEXT NOT NULL,
            agent_id TEXT NOT NULL,
            settings_json TEXT NOT NULL,
            enabled INTEGER NOT NULL DEFAULT 1,
            hidden INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE colleague_connections (
            namespace_id TEXT NOT NULL,
            agent_id TEXT NOT NULL,
            config_id TEXT NOT NULL,
            channel TEXT NOT NULL,
            connection_key TEXT NOT NULL
        );
        """
    )
    conn.execute(
        "INSERT INTO colleagues VALUES (?, ?, ?, 1, 0)",
        ("default", "col_xiaojiu", json.dumps({"name": "小九", "description": "办公助理", "avatar_hue": 215})),
    )
    conn.execute(
        "INSERT INTO colleagues VALUES (?, ?, ?, 1, 0)",
        ("default", "col_feishu_bot", json.dumps({"name": "小九", "description": "办公助理"})),
    )
    conn.execute(
        "INSERT INTO colleague_connections VALUES (?, ?, ?, ?, ?)",
        ("default", "col_feishu_bot", "col_xiaojiu", "feishu", "cli_xxx"),
    )
    conn.commit()
    conn.close()

    # Populate colleague workspaces: web output + feishu output + imports.
    web_out = jm_dir / "workspaces" / "default" / "col_xiaojiu" / "sessions" / "s1" / "output"
    web_out.mkdir(parents=True)
    (web_out / "周报汇总.md").write_text("# 周报", encoding="utf-8")

    web_imp = jm_dir / "workspaces" / "default" / "col_xiaojiu" / "sessions" / "s1" / "imports"
    web_imp.mkdir(parents=True)
    (web_imp / "外部参考.pdf").write_bytes(b"%PDF-1.4")

    fs_out = jm_dir / "workspaces" / "default" / "col_feishu_bot" / "sessions" / "s2" / "output"
    fs_out.mkdir(parents=True)
    (fs_out / "群汇报.pptx").write_bytes(b"PK\x03\x04")

    listed = list_colleagues(jm_dir=jm_dir)
    assert len(listed["colleagues"]) == 1
    assert listed["colleagues"][0]["name"] == "小九"
    assert set(listed["colleagues"][0]["channels"]) == {"web", "feishu"}

    # Default flow='output' returns 2 outputs, grouped under 小九 across web + feishu.
    scanned = scan_colleague_artifacts(jm_dir=jm_dir, library_root=lib_root)
    assert scanned["filtered_count"] == 2
    assert len(scanned["by_colleague"]) == 1
    assert set(scanned["by_colleague"][0]["channels"]) == {"web", "feishu"}
    assert len(scanned["by_channel"]) == 2

    # Channel filter = feishu returns only the Feishu PPT.
    feishu_only = scan_colleague_artifacts(channel="feishu", jm_dir=jm_dir, library_root=lib_root)
    assert feishu_only["filtered_count"] == 1
    assert feishu_only["items"][0]["name"] == "群汇报.pptx"

    # Flow='all' includes imports too.
    all_flows = scan_colleague_artifacts(flow="all", jm_dir=jm_dir, library_root=lib_root)
    assert all_flows["filtered_count"] == 3

    # Dispatch library file safely into colleague's official `resources/library_inbox/`.
    doc = create_text_file("", "季度目标.md", "# Q4", root=lib_root)
    dispatched = dispatch_to_colleague(
        colleague_id="col_xiaojiu",
        items=[{"source": "library", "path": doc["path"]}],
        instruction="请帮我拆解执行计划",
        jm_dir=jm_dir,
        library_root=lib_root,
    )
    assert dispatched["colleague_id"] == "col_xiaojiu"
    assert dispatched["files"][0]["workspace_path"] == "resources/library_inbox/季度目标.md"
    copied = jm_dir / "workspaces" / "default" / "col_xiaojiu" / "resources" / "library_inbox" / "季度目标.md"
    assert copied.is_file()
    assert "resources/library_inbox/季度目标.md" in dispatched["prompt_text"]


def test_custom_category_upload_override_and_counts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clear_scanner_cache()
    profile_root = tmp_path / "profile"
    sessions_dir = profile_root / "agent" / "sessions"
    teams_dir = profile_root / ".agent_teams"
    lib_root = profile_root / "library"
    lib_root.mkdir(parents=True)

    monkeypatch.setattr("jiuwenswarm.genesis_library.storage.get_profile_data_dir", lambda: profile_root)
    monkeypatch.setattr("jiuwenswarm.genesis_library.storage.get_workspace_root_dir", lambda: profile_root)
    monkeypatch.setattr("jiuwenswarm.genesis_library.storage.get_agent_sessions_dir", lambda: sessions_dir)
    monkeypatch.setattr("jiuwenswarm.genesis_library.storage.get_agent_teams_dir", lambda: teams_dir)
    monkeypatch.setattr(
        "jiuwenswarm.genesis_library.storage.get_agent_workspace_dir",
        lambda: profile_root / "agent" / "workspace",
    )

    create_folder("", "测试", root=lib_root)
    create_folder("", "归档", root=lib_root)

    # 1. Uploading a .pdf while "sheet_slide" category is active binds the override immediately.
    uploaded = save_uploaded_file("测试", "接口规范.pdf", b"%PDF-1.4 demo", category="sheet_slide", root=lib_root)
    assert uploaded["category"] == "sheet_slide"
    assert uploaded["category_custom"] is True

    # Also upload a normal .md (auto -> document) and an unknown .bin (auto -> other).
    create_text_file("测试", "说明.md", "# hi", root=lib_root)
    save_uploaded_file("测试", "blob.xyz", b"\x00\x01", root=lib_root)

    listed_slides = list_entries(view="folder", rel_path="测试", category="sheet_slide", root=lib_root)
    assert [i["name"] for i in listed_slides["items"]] == ["接口规范.pdf"]
    assert listed_slides["category_counts"] == {
        "all": 3,
        "document": 1,
        "sheet_slide": 1,
        "media_web": 0,
        "code": 0,
        "other": 1,
    }

    # 2. Override survives rename and move.
    renamed = rename_entry("测试/接口规范.pdf", "接口规范_v2.pdf", root=lib_root)
    assert renamed["category"] == "sheet_slide"
    assert renamed["category_custom"] is True

    moved = move_entries(["测试/接口规范_v2.pdf"], "归档", root=lib_root)
    assert moved[0]["path"] == "归档/接口规范_v2.pdf"
    assert moved[0]["category"] == "sheet_slide"
    assert moved[0]["category_custom"] is True

    # 3. Manual override change and reset to auto via set_item_category.
    changed = set_item_category(moved[0]["key"], "code", root=lib_root)
    assert changed["category"] == "code"
    assert changed["category_custom"] is True

    reset = set_item_category(moved[0]["key"], None, root=lib_root)
    assert reset["category"] is None
    assert reset["category_custom"] is False

    listed_archive = list_entries(view="folder", rel_path="归档", root=lib_root)
    assert listed_archive["items"][0]["category"] == "document"
    assert listed_archive["items"][0]["category_custom"] is False

    # 4. Router endpoints: upload with ?category=... and PATCH /api/genesis/library/category.
    h_up = _DummyHandler(
        "POST",
        "/api/genesis/library/upload?parent_path=%E6%B5%8B%E8%AF%95&category=media_web",
        body=b"%PDF-1.4 routed",
        headers={
            "Sec-Fetch-Site": "same-origin",
            "X-File-Name": "spec.pdf",
            "Content-Type": "application/pdf",
        },
    )
    assert dispatch_genesis_library_request(h_up, urlparse(h_up.path)) is True
    assert h_up.status == 201
    assert h_up.json_payload is not None
    up_item = h_up.json_payload["item"]
    assert up_item["category"] == "media_web"
    assert up_item["category_custom"] is True

    h_patch = _DummyHandler(
        "PATCH",
        "/api/genesis/library/category",
        body=json.dumps({"key": up_item["key"], "category": "code"}).encode(),
        headers={"Sec-Fetch-Site": "same-origin"},
    )
    assert dispatch_genesis_library_request(h_patch, urlparse(h_patch.path)) is True
    assert h_patch.status == 200
    assert h_patch.json_payload is not None
    assert h_patch.json_payload["category"] == "code"

    # 5. Task artifact category override & category_counts.
    sdir = sessions_dir / "sess_cat"
    sdir.mkdir(parents=True)
    art_pdf = sdir / "report.pdf"
    art_pdf.write_bytes(b"%PDF-1.4")
    (sdir / "metadata.json").write_text(json.dumps({"title": "分类测试任务"}), encoding="utf-8")
    (sdir / "history.jsonl").write_text(
        json.dumps(
            {
                "event": "chat.file_download",
                "timestamp": 1733000500,
                "payload": {"files": [{"name": "report.pdf", "path": str(art_pdf)}]},
            }
        )
        + "\n",
        encoding="utf-8",
    )

    scanned_before = scan_all_artifacts(sessions_dir=sessions_dir, teams_dir=teams_dir, library_root=lib_root)
    assert scanned_before["category_counts"]["document"] == 1
    assert scanned_before["category_counts"]["sheet_slide"] == 0
    art_key = scanned_before["items"][0]["key"]

    set_item_category(art_key, "sheet_slide", root=lib_root)
    scanned_after = scan_all_artifacts(
        category="sheet_slide",
        sessions_dir=sessions_dir,
        teams_dir=teams_dir,
        library_root=lib_root,
    )
    assert scanned_after["filtered_count"] == 1
    assert scanned_after["items"][0]["category"] == "sheet_slide"
    assert scanned_after["items"][0]["category_custom"] is True
    assert scanned_after["category_counts"]["sheet_slide"] == 1
    assert scanned_after["category_counts"]["document"] == 0


def _make_test_dir_link(link: Path, target: Path) -> None:
    import os
    import subprocess

    link.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(target)],
            check=True,
            capture_output=True,
        )
    else:
        link.symlink_to(target, target_is_directory=True)


def test_artifact_access_blocks_system_state_files_and_history_injection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from jiuwenswarm.genesis_library.storage import resolve_readable_file

    clear_scanner_cache()
    data_root = tmp_path / ".jiuwenswarm"
    profile_root = data_root / "profile"
    sessions_dir = profile_root / "agent" / "sessions"
    teams_dir = profile_root / ".agent_teams"
    lib_root = profile_root / "library"
    lib_root.mkdir(parents=True)

    # Populate sensitive system-state files outside profile/.
    auth_file = data_root / "auth" / "credentials.json"
    auth_file.parent.mkdir(parents=True)
    auth_file.write_text('{"token": "secret"}', encoding="utf-8")
    env_file = data_root / "config" / ".env"
    env_file.parent.mkdir(parents=True)
    env_file.write_text("API_KEY=secret\n", encoding="utf-8")
    cfg_file = data_root / "config" / "config.yaml"
    cfg_file.write_text("api_key: secret\n", encoding="utf-8")

    monkeypatch.setattr("jiuwenswarm.genesis_library.storage.get_user_workspace_dir", lambda: data_root)
    monkeypatch.setattr("jiuwenswarm.genesis_library.storage.get_profile_data_dir", lambda: profile_root)
    monkeypatch.setattr("jiuwenswarm.genesis_library.storage.get_workspace_root_dir", lambda: profile_root)
    monkeypatch.setattr("jiuwenswarm.genesis_library.storage.get_agent_sessions_dir", lambda: sessions_dir)
    monkeypatch.setattr("jiuwenswarm.genesis_library.storage.get_agent_teams_dir", lambda: teams_dir)
    monkeypatch.setattr(
        "jiuwenswarm.genesis_library.storage.get_agent_workspace_dir",
        lambda: profile_root / "agent" / "workspace",
    )

    # Inject sensitive system paths into history.jsonl; scanner must drop them.
    sdir = sessions_dir / "sess_sec"
    sdir.mkdir(parents=True)
    (sdir / "metadata.json").write_text(json.dumps({"title": "安全测试"}), encoding="utf-8")
    (sdir / "history.jsonl").write_text(
        json.dumps(
            {
                "event": "chat.file_download",
                "timestamp": 1733000900,
                "payload": {
                    "files": [
                        {"name": "credentials.json", "path": str(auth_file)},
                        {"name": ".env", "path": str(env_file)},
                        {"name": "config.yaml", "path": str(cfg_file)},
                    ]
                },
            }
        )
        + "\n",
        encoding="utf-8",
    )

    scanned = scan_all_artifacts(sessions_dir=sessions_dir, teams_dir=teams_dir, library_root=lib_root)
    assert scanned["total_count"] == 0

    for sensitive in (auth_file, env_file, cfg_file):
        with pytest.raises(LibraryError) as exc_info:
            resolve_readable_file(
                "artifact",
                str(sensitive),
                root=lib_root,
                allow_path_predicate=lambda _p: True,
            )
        assert exc_info.value.status_code == 403


def test_library_rejects_links_and_safe_purge_trash_protects_targets(tmp_path: Path) -> None:
    lib_root = tmp_path / "library"
    lib_root.mkdir()
    outside = tmp_path / "outside_user_dir"
    outside.mkdir()
    sentinel = outside / "important.txt"
    sentinel.write_text("must not be deleted", encoding="utf-8")

    # Direct link inside library is hidden from listing and rejected by direct access.
    create_folder("", "Normal", root=lib_root)
    nested_link = lib_root / "Normal" / "linked_outside"
    _make_test_dir_link(nested_link, outside)

    listed = list_entries(rel_path="Normal", root=lib_root)
    assert listed["items"] == []
    with pytest.raises(LibraryError) as exc_info:
        list_entries(rel_path="Normal/linked_outside", root=lib_root)
    assert exc_info.value.code == "FORBIDDEN_LINK"

    # Moving the parent folder to trash and purging must unlink without touching outside target.
    trashed = move_to_trash(["Normal"], root=lib_root)
    assert len(trashed) == 1
    purge_trash(trash_id=trashed[0]["trash_id"], root=lib_root)
    assert sentinel.read_text(encoding="utf-8") == "must not be deleted"

    # Tampered trash_id traversal in metadata must not delete outside .trash.
    victim = lib_root / "victim.txt"
    victim.write_text("keep me", encoding="utf-8")
    meta_file = lib_root / ".library_meta.json"
    meta_data = json.loads(meta_file.read_text(encoding="utf-8"))
    meta_data["trash"].append(
        {
            "trash_id": "..",
            "original_path": "victim.txt",
            "name": "victim.txt",
            "is_dir": False,
        }
    )
    meta_file.write_text(json.dumps(meta_data), encoding="utf-8")
    purge_trash(trash_id="..", root=lib_root)
    assert victim.read_text(encoding="utf-8") == "keep me"


def test_artifact_scanner_separates_deliverables_and_intermediate_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from jiuwenswarm.genesis_library.storage import resolve_readable_file

    clear_scanner_cache()
    profile_root = tmp_path / "profile"
    sessions_dir = profile_root / "agent" / "sessions"
    teams_dir = profile_root / ".agent_teams"
    lib_root = profile_root / "library"
    lib_root.mkdir(parents=True)

    monkeypatch.setattr("jiuwenswarm.genesis_library.storage.get_profile_data_dir", lambda: profile_root)
    monkeypatch.setattr("jiuwenswarm.genesis_library.storage.get_workspace_root_dir", lambda: profile_root)
    monkeypatch.setattr("jiuwenswarm.genesis_library.storage.get_agent_sessions_dir", lambda: sessions_dir)
    monkeypatch.setattr("jiuwenswarm.genesis_library.storage.get_agent_teams_dir", lambda: teams_dir)
    monkeypatch.setattr(
        "jiuwenswarm.genesis_library.storage.get_agent_workspace_dir",
        lambda: profile_root / "agent" / "workspace",
    )

    # --- Session 1: Team contract review with explicit chat.file + work/ drafts & scripts ---
    s1 = sessions_dir / "sess_contract"
    s1.mkdir(parents=True)
    (s1 / "metadata.json").write_text(
        json.dumps({"title": "审查下这份合同", "updated_at": 1733100000}),
        encoding="utf-8",
    )
    team_chat = teams_dir / "jiuwen_team_sess_contract" / "team-workspace" / "artifacts" / "2026-12-03" / "chat-1"
    out_dir = team_chat / "outputs"
    work_dir = team_chat / "work" / "legal_member"
    out_dir.mkdir(parents=True)
    work_dir.mkdir(parents=True)
    (team_chat / ".session_id").write_text("sess_contract", encoding="utf-8")

    final_report = out_dir / "保定稀土邮箱购买合同_审查报告.md"
    final_report.write_text("# 合同审查报告", encoding="utf-8")
    # Undelivered shared draft placed alongside outputs/ should also be treated as intermediate
    # once an explicit chat.file delivery exists.
    shared_draft = out_dir / "02_风险与谈判建议.md"
    shared_draft.write_text("# 风险建议", encoding="utf-8")
    for fname, content in [
        ("01_合同条款分析.md", "# 条款分析"),
        ("00_合同全文.md", "# 全文"),
        ("raw_extract.txt", "raw text"),
        ("docx_extract.py", "print('docx')"),
        ("extract.py", "print('extract')"),
    ]:
        (work_dir / fname).write_text(content, encoding="utf-8")

    # User-uploaded source contract should never be scanned as an AI artifact.
    user_upload = tmp_path / "原合同.docx"
    user_upload.write_bytes(b"PK\x03\x04")
    (s1 / "history.jsonl").write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "role": "user",
                        "event_type": "chat.user",
                        "timestamp": 1733100010,
                        "files": [{"name": "原合同.docx", "path": str(user_upload)}],
                    }
                ),
                json.dumps(
                    {
                        "role": "assistant",
                        "event_type": "chat.file",
                        "timestamp": 1733100100,
                        "files": [{"name": final_report.name, "path": str(final_report)}],
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    # --- Session 2: Model wrote final deliverable in work/ but explicitly delivered via chat.file ---
    s2 = sessions_dir / "sess_work_delivered"
    s2.mkdir(parents=True)
    (s2 / "metadata.json").write_text(
        json.dumps({"title": "工作目录显式交付", "updated_at": 1733090000}),
        encoding="utf-8",
    )
    s2_work = teams_dir / "jiuwen_team_sess_work_delivered" / "team-workspace" / "artifacts" / "2026-12-03" / "chat-1" / "work" / "agent"
    s2_work.mkdir(parents=True)
    delivered_from_work = s2_work / "最终结论.md"
    delivered_from_work.write_text("# 结论", encoding="utf-8")
    scratch_py = s2_work / "helper.py"
    scratch_py.write_text("pass\n", encoding="utf-8")
    (s2 / "history.jsonl").write_text(
        json.dumps(
            {
                "role": "assistant",
                "event_type": "chat.file",
                "timestamp": 1733090100,
                "files": [{"name": delivered_from_work.name, "path": str(delivered_from_work)}],
            }
        )
        + "\n",
        encoding="utf-8",
    )

    # --- Session 3: No chat.file; only outputs/ has a script -> safeguard keeps outputs/ as deliverable ---
    s3 = sessions_dir / "sess_script_only"
    s3.mkdir(parents=True)
    (s3 / "metadata.json").write_text(
        json.dumps({"title": "写个提取脚本", "updated_at": 1733080000}),
        encoding="utf-8",
    )
    s3_out = teams_dir / "jiuwen_team_sess_script_only" / "team-workspace" / "artifacts" / "2026-12-03" / "chat-1" / "outputs"
    s3_out.mkdir(parents=True)
    script_out = s3_out / "extract.py"
    script_out.write_text("print('requested script')\n", encoding="utf-8")

    # 1. Default view (deliverables focus): clean main list + intermediate drawer per group.
    default_res = scan_all_artifacts(sessions_dir=sessions_dir, teams_dir=teams_dir, library_root=lib_root)
    assert default_res["deliverable_count"] == 3
    assert default_res["intermediate_count"] == 7
    assert default_res["total_count"] == 3
    assert default_res["filtered_count"] == 3
    assert {i["name"] for i in default_res["items"]} == {
        "保定稀土邮箱购买合同_审查报告.md",
        "最终结论.md",
        "extract.py",
    }
    assert "原合同.docx" not in {i["name"] for i in default_res["items"]}
    # Category counts in default mode only count deliverables (1 script deliverable, not 3).
    assert default_res["category_counts"]["code"] == 1
    assert default_res["category_counts"]["document"] == 2

    contract_group = next(g for g in default_res["groups"] if g["session_id"] == "sess_contract")
    assert contract_group["deliverable_count"] == 1
    assert contract_group["intermediate_count"] == 6
    assert [i["name"] for i in contract_group["items"]] == ["保定稀土邮箱购买合同_审查报告.md"]
    assert contract_group["items"][0]["artifact_role"] == "deliverable"
    assert {i["name"] for i in contract_group["intermediate_items"]} == {
        "02_风险与谈判建议.md",
        "01_合同条款分析.md",
        "00_合同全文.md",
        "raw_extract.txt",
        "docx_extract.py",
        "extract.py",
    }
    assert all(i["artifact_role"] == "intermediate" for i in contract_group["intermediate_items"])

    # 2. Include intermediate mode exposes all 10 files and updates category counts accordingly.
    full_res = scan_all_artifacts(
        include_intermediate=True,
        sessions_dir=sessions_dir,
        teams_dir=teams_dir,
        library_root=lib_root,
    )
    assert full_res["total_count"] == 10
    assert full_res["filtered_count"] == 10
    assert full_res["category_counts"]["code"] == 4

    # 3. Searching finds intermediate files even when include_intermediate=False.
    search_res = scan_all_artifacts(
        q="合同条款分析",
        sessions_dir=sessions_dir,
        teams_dir=teams_dir,
        library_root=lib_root,
    )
    assert search_res["filtered_count"] == 1
    assert search_res["items"][0]["name"] == "01_合同条款分析.md"
    assert search_res["items"][0]["artifact_role"] == "intermediate"

    # 4. Starring an intermediate file surfaces it under favorites_only and keeps it readable.
    inter_item = search_res["items"][0]
    assert resolve_readable_file("artifact", inter_item["path"], root=lib_root) == Path(inter_item["path"]).resolve()
    toggle_favorite(
        inter_item["key"],
        True,
        source="artifact",
        path=inter_item["path"],
        name=inter_item["name"],
        session_id="sess_contract",
        session_title="审查下这份合同",
        root=lib_root,
    )
    fav_res = scan_all_artifacts(
        favorites_only=True,
        sessions_dir=sessions_dir,
        teams_dir=teams_dir,
        library_root=lib_root,
    )
    assert fav_res["filtered_count"] == 1
    assert fav_res["items"][0]["name"] == "01_合同条款分析.md"

    # 5. Router forwards include_intermediate query parameter properly.
    monkeypatch.setattr("jiuwenswarm.genesis_library.artifact_scanner.get_agent_sessions_dir", lambda: sessions_dir)
    monkeypatch.setattr("jiuwenswarm.genesis_library.artifact_scanner.get_agent_teams_dir", lambda: teams_dir)
    h_default = _DummyHandler("GET", "/api/genesis/library/artifacts")
    assert dispatch_genesis_library_request(h_default, urlparse(h_default.path)) is True
    assert h_default.status == 200
    assert h_default.json_payload is not None
    assert h_default.json_payload["deliverable_count"] == 3
    assert h_default.json_payload["intermediate_count"] == 7

    h_full = _DummyHandler("GET", "/api/genesis/library/artifacts?include_intermediate=1")
    assert dispatch_genesis_library_request(h_full, urlparse(h_full.path)) is True
    assert h_full.status == 200
    assert h_full.json_payload is not None
    assert h_full.json_payload["filtered_count"] == 10
