"""Read-only scanner & safe workspace dispatcher for Digital Employee (JiuwenMate) files.

Respects JiuwenMate PA-08 / PA-14 isolation boundaries:
- Reads agents.sqlite3 in strict read-only mode (never mutates JiuwenMate DB).
- Scans only owner workspaces under <root>/profile/jiuwenmate/workspaces/.
- Dispatches user-selected Library files into the colleague's official agent-shared
  directory ``resources/library_inbox/`` so the colleague's WorkspaceReadScope allows
  reading them natively via relative paths without modifying JiuwenMate backend code.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import sqlite3
from pathlib import Path
from typing import Any

from jiuwenswarm.common.paths import get_jiuwenmate_dir
from jiuwenswarm.genesis_library.storage import (
    LibraryError,
    artifact_item_key,
    classify_file,
    compute_category_counts,
    get_archived_source_map,
    get_library_root,
    guess_mime_type,
    is_link_entry,
    load_meta,
    normalize_abs_path,
    record_recent,
    register_known_artifact_path,
    resolve_effective_category,
    resolve_library_path,
    resolve_readable_file,
    validate_entry_name,
)

logger = logging.getLogger(__name__)

_NOISE_NAMES = frozenset({".DS_Store", "Thumbs.db", "desktop.ini"})
_NOISE_SUFFIXES = frozenset({".tmp", ".temp", ".pyc", ".pyo", ".lock", ".swp", ".bak"})
_CHANNEL_LABELS = {
    "web": "Web",
    "feishu": "飞书",
    "dingtalk": "钉钉",
    "welink": "WeLink",
}


def _is_noise_file(path: Path) -> bool:
    name = path.name
    if not name or name.startswith(".") or name in _NOISE_NAMES:
        return True
    if path.suffix.lower() in _NOISE_SUFFIXES:
        return True
    return False


def _open_readonly_db(db_path: Path) -> sqlite3.Connection | None:
    if not db_path.is_file():
        return None
    try:
        uri = f"file:{db_path.resolve().as_posix()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=2.0)
        conn.row_factory = sqlite3.Row
        return conn
    except sqlite3.Error as exc:
        logger.debug("[genesis_library] Cannot open JiuwenMate DB read-only: %s", exc)
        return None


def _load_colleague_directory(
    jm_dir: Path | None = None,
) -> tuple[list[dict[str, Any]], dict[tuple[str, str], dict[str, Any]]]:
    """Load colleague metadata & map (namespace_id, agent_id) -> colleague+channel info."""
    base = (jm_dir or get_jiuwenmate_dir()).resolve()
    workspaces_root = base / "workspaces"
    db_path = base / "agents.sqlite3"
    conn = _open_readonly_db(db_path)
    if conn is None:
        return [], {}

    colleagues_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    agent_to_context: dict[tuple[str, str], dict[str, Any]] = {}

    try:
        rows = conn.execute(
            "SELECT namespace_id, agent_id, settings_json, enabled, COALESCE(hidden, 0) AS hidden "
            "FROM colleagues"
        ).fetchall()
    except sqlite3.Error:
        try:
            rows = conn.execute(
                "SELECT namespace_id, agent_id, settings_json, enabled, 0 AS hidden FROM colleagues"
            ).fetchall()
        except sqlite3.Error:
            conn.close()
            return [], {}

    connection_rows: list[sqlite3.Row] = []
    try:
        connection_rows = conn.execute(
            "SELECT namespace_id, agent_id, config_id, channel, connection_key "
            "FROM colleague_connections"
        ).fetchall()
    except sqlite3.Error:
        connection_rows = []
    finally:
        conn.close()

    # Dedicated IM agent rows appear in colleague_connections (agent_id != config_id).
    dedicated_im_agents: dict[tuple[str, str], tuple[str, str]] = {}
    channels_by_colleague: dict[tuple[str, str], set[str]] = {}
    for crow in connection_rows:
        ns = str(crow["namespace_id"])
        ag = str(crow["agent_id"])
        cfg = str(crow["config_id"])
        ch = str(crow["channel"] or "web").lower()
        dedicated_im_agents[(ns, ag)] = (cfg, ch)
        channels_by_colleague.setdefault((ns, cfg), set()).add(ch)

    for row in rows:
        ns = str(row["namespace_id"])
        ag = str(row["agent_id"])
        if bool(row["hidden"]):
            continue
        if (ns, ag) in dedicated_im_agents and dedicated_im_agents[(ns, ag)][0] != ag:
            # Handled as an IM connection of its parent colleague.
            continue
        try:
            settings = json.loads(row["settings_json"] or "{}")
            if not isinstance(settings, dict):
                settings = {}
        except json.JSONDecodeError:
            settings = {}

        name = str(settings.get("name") or ag).strip() or ag
        description = str(settings.get("description") or "").strip()
        category = str(settings.get("category") or "custom").strip()
        avatar_hue = settings.get("avatar_hue")
        if not isinstance(avatar_hue, int):
            avatar_hue = sum(ord(c) for c in name) % 360
        channels = sorted({"web", *channels_by_colleague.get((ns, ag), set())})
        workspace_dir = workspaces_root / ns / ag

        info = {
            "id": ag,
            "namespace_id": ns,
            "name": name,
            "description": description,
            "category": category,
            "avatar_hue": avatar_hue,
            "enabled": bool(row["enabled"]),
            "channels": channels,
            "workspace_dir": str(workspace_dir),
        }
        colleagues_by_key[(ns, ag)] = info
        agent_to_context[(ns, ag)] = {
            "colleague_id": ag,
            "colleague_name": name,
            "avatar_hue": avatar_hue,
            "channel": "web",
        }

    # Map dedicated IM agents back to their parent colleague.
    for (ns, im_agent_id), (cfg_id, ch) in dedicated_im_agents.items():
        parent = colleagues_by_key.get((ns, cfg_id))
        if parent:
            agent_to_context[(ns, im_agent_id)] = {
                "colleague_id": parent["id"],
                "colleague_name": parent["name"],
                "avatar_hue": parent["avatar_hue"],
                "channel": ch,
            }

    colleagues = sorted(
        colleagues_by_key.values(),
        key=lambda c: (not c["enabled"], c["name"].lower()),
    )
    return colleagues, agent_to_context


def list_colleagues(jm_dir: Path | None = None) -> dict[str, Any]:
    """Return active Digital Employees for filtering and file dispatch."""
    colleagues, _ = _load_colleague_directory(jm_dir)
    return {"colleagues": colleagues}


def scan_colleague_artifacts(
    colleague_id: str = "",
    channel: str = "all",
    flow: str = "output",
    category: str = "all",
    q: str = "",
    favorites_only: bool = False,
    jm_dir: Path | None = None,
    library_root: Path | None = None,
) -> dict[str, Any]:
    """Scan all Digital Employee workspaces and return multi-dimensional grouped views."""
    base = (jm_dir or get_jiuwenmate_dir()).resolve()
    workspaces_root = base / "workspaces"
    colleagues, agent_to_context = _load_colleague_directory(base)
    meta = load_meta(library_root)
    favorites = meta.get("favorites", {})
    archived_map = get_archived_source_map(library_root)

    query = (q or "").strip().lower()
    cat = (category or "all").strip().lower()
    chan_filter = (channel or "all").strip().lower()
    flow_filter = (flow or "output").strip().lower()  # 'output' | 'imports' | 'all'
    cid_filter = (colleague_id or "").strip()

    all_items: list[dict[str, Any]] = []
    pre_cat_items: list[dict[str, Any]] = []
    total_output_count = 0

    if workspaces_root.is_dir():
        for ns_dir in workspaces_root.iterdir():
            if not ns_dir.is_dir() or ns_dir.name.startswith("."):
                continue
            ns_id = ns_dir.name
            for agent_dir in ns_dir.iterdir():
                if not agent_dir.is_dir() or agent_dir.name.startswith("."):
                    continue
                ag_id = agent_dir.name
                ctx = agent_to_context.get(
                    (ns_id, ag_id),
                    {
                        "colleague_id": ag_id,
                        "colleague_name": ag_id,
                        "avatar_hue": sum(ord(c) for c in ag_id) % 360,
                        "channel": "web",
                    },
                )
                sessions_dir = agent_dir / "sessions"
                if not sessions_dir.is_dir():
                    continue
                for sess_dir in sessions_dir.iterdir():
                    if not sess_dir.is_dir() or sess_dir.name.startswith("."):
                        continue
                    for bucket in ("output", "imports"):
                        bucket_dir = sess_dir / bucket
                        if not bucket_dir.is_dir() or is_link_entry(bucket_dir):
                            continue
                        for dirpath, dirnames, filenames in os.walk(bucket_dir, followlinks=False):
                            current_dir = Path(dirpath)
                            dirnames[:] = [
                                d
                                for d in dirnames
                                if not d.startswith(".") and not is_link_entry(current_dir / d)
                            ]
                            for fname in filenames:
                                fpath = current_dir / fname
                                if is_link_entry(fpath) or not fpath.is_file() or _is_noise_file(fpath):
                                    continue
                                try:
                                    resolved = fpath.resolve()
                                    if not resolved.is_relative_to(workspaces_root):
                                        continue
                                    stat = resolved.stat()
                                except OSError:
                                    continue
                                if bucket == "output":
                                    total_output_count += 1

                                norm_abs = normalize_abs_path(resolved)
                                register_known_artifact_path(resolved)
                                key = artifact_item_key(resolved)
                                is_fav = key in favorites
                                file_type, _ = classify_file(resolved.name)
                                filter_group, cat_custom = resolve_effective_category(resolved.name, key, meta)
                                item_channel = ctx["channel"]

                                item = {
                                    "key": key,
                                    "source": "artifact",
                                    "name": resolved.name,
                                    "path": str(resolved),
                                    "abs_path": str(resolved),
                                    "size": stat.st_size,
                                    "mtime_ms": int(stat.st_mtime * 1000),
                                    "is_dir": False,
                                    "file_type": file_type,
                                    "category": filter_group,
                                    "category_custom": cat_custom,
                                    "mime_type": guess_mime_type(resolved.name),
                                    "editable": False,
                                    "is_favorite": is_fav,
                                    "archived_rel_path": archived_map.get(norm_abs),
                                    "colleague_id": ctx["colleague_id"],
                                    "colleague_name": ctx["colleague_name"],
                                    "colleague_avatar_hue": ctx["avatar_hue"],
                                    "channel": item_channel,
                                    "channel_label": _CHANNEL_LABELS.get(item_channel, item_channel),
                                    "flow": bucket,
                                    "source_session_id": sess_dir.name,
                                    "source_session_title": f"{ctx['colleague_name']} · {_CHANNEL_LABELS.get(item_channel, item_channel)}",
                                }

                                if flow_filter != "all" and bucket != flow_filter:
                                    continue
                                if cid_filter and item["colleague_id"] != cid_filter:
                                    continue
                                if chan_filter != "all" and item_channel != chan_filter:
                                    continue
                                if favorites_only and not is_fav:
                                    continue
                                if query:
                                    hay = " ".join(
                                        [
                                            item["name"],
                                            item["colleague_name"],
                                            item["channel_label"],
                                        ]
                                    ).lower()
                                    if query not in hay:
                                        continue
                                pre_cat_items.append(item)
                                if cat != "all" and filter_group != cat:
                                    continue
                                all_items.append(item)

    all_items.sort(key=lambda x: x["mtime_ms"], reverse=True)

    # Group by colleague.
    by_colleague_map: dict[str, dict[str, Any]] = {}
    for item in all_items:
        cid = item["colleague_id"]
        grp = by_colleague_map.get(cid)
        if grp is None:
            grp = {
                "colleague_id": cid,
                "colleague_name": item["colleague_name"],
                "avatar_hue": item["colleague_avatar_hue"],
                "channels": [],
                "updated_at": item["mtime_ms"],
                "items": [],
            }
            by_colleague_map[cid] = grp
        if item["channel"] not in grp["channels"]:
            grp["channels"].append(item["channel"])
        grp["updated_at"] = max(grp["updated_at"], item["mtime_ms"])
        grp["items"].append(item)
    by_colleague = sorted(by_colleague_map.values(), key=lambda g: g["updated_at"], reverse=True)

    # Group by channel.
    by_channel_map: dict[str, dict[str, Any]] = {}
    for item in all_items:
        ch = item["channel"]
        grp = by_channel_map.get(ch)
        if grp is None:
            grp = {
                "channel": ch,
                "channel_label": item["channel_label"],
                "updated_at": item["mtime_ms"],
                "items": [],
            }
            by_channel_map[ch] = grp
        grp["updated_at"] = max(grp["updated_at"], item["mtime_ms"])
        grp["items"].append(item)
    by_channel = sorted(by_channel_map.values(), key=lambda g: g["updated_at"], reverse=True)

    return {
        "total_count": total_output_count,
        "filtered_count": len(all_items),
        "category_counts": compute_category_counts(pre_cat_items),
        "colleagues": colleagues,
        "by_colleague": by_colleague,
        "by_channel": by_channel,
        "items": all_items,
    }


def _unique_dest(parent: Path, filename: str) -> Path:
    candidate = parent / filename
    if not candidate.exists():
        return candidate
    stem = Path(filename).stem
    suffix = Path(filename).suffix
    idx = 1
    while True:
        nxt = parent / f"{stem} ({idx}){suffix}"
        if not nxt.exists():
            return nxt
        idx += 1


def dispatch_to_colleague(
    colleague_id: str,
    items: list[dict[str, Any]] | None = None,
    folder_path: str | None = None,
    instruction: str = "",
    jm_dir: Path | None = None,
    library_root: Path | None = None,
) -> dict[str, Any]:
    """Copy Library files into colleague's official `resources/library_inbox/` workspace dir.

    Returns workspace-relative paths & a ready-to-send prompt so the colleague can read
    them immediately inside its PA-14 sandboxed WorkspaceReadScope.
    """
    base_jm = (jm_dir or get_jiuwenmate_dir()).resolve()
    base_lib = (library_root or get_library_root()).resolve()
    colleagues, _ = _load_colleague_directory(base_jm)
    target = next((c for c in colleagues if c["id"] == colleague_id), None)
    if target is None:
        raise LibraryError(404, "COLLEAGUE_NOT_FOUND", "Target digital employee not found.")

    workspace_dir = Path(target["workspace_dir"]).resolve()
    workspaces_root = (base_jm / "workspaces").resolve()
    if not workspace_dir.is_relative_to(workspaces_root):
        raise LibraryError(403, "FORBIDDEN_WORKSPACE", "Invalid colleague workspace path.")

    inbox_dir = (workspace_dir / "resources" / "library_inbox").resolve()
    if not inbox_dir.is_relative_to(workspace_dir):
        raise LibraryError(403, "FORBIDDEN_WORKSPACE", "Invalid inbox path.")
    inbox_dir.mkdir(parents=True, exist_ok=True)

    sources_to_copy: list[tuple[Path, str, str]] = []  # (abs_path, source_type, orig_path)

    if folder_path is not None:
        folder_dir, _ = resolve_library_path(folder_path, base_lib)
        if not folder_dir.is_dir():
            raise LibraryError(404, "FOLDER_NOT_FOUND", "Folder does not exist.")
        for dirpath, dirnames, filenames in os.walk(folder_dir, followlinks=False):
            current_dir = Path(dirpath)
            dirnames[:] = [
                d
                for d in sorted(dirnames)
                if not d.startswith(".") and not is_link_entry(current_dir / d)
            ]
            for fname in sorted(filenames):
                child = current_dir / fname
                if is_link_entry(child) or _is_noise_file(child) or not child.is_file():
                    continue
                sources_to_copy.append((child.resolve(), "library", child.relative_to(base_lib).as_posix()))
        sources_to_copy = sources_to_copy[:20]
    else:
        for entry in items or []:
            if not isinstance(entry, dict):
                continue
            src_type = str(entry.get("source") or "library")
            src_path = str(entry.get("path") or "")
            if not src_path:
                continue
            resolved = resolve_readable_file(src_type, src_path, root=base_lib)
            sources_to_copy.append((resolved, src_type, src_path))

    if not sources_to_copy:
        raise LibraryError(400, "NO_FILES", "No readable files selected to dispatch.")

    dispatched: list[dict[str, str]] = []
    for abs_src, src_type, orig_path in sources_to_copy:
        clean_name = validate_entry_name(abs_src.name)
        dest = _unique_dest(inbox_dir, clean_name)
        shutil.copy2(abs_src, dest)
        rel_ws_path = dest.relative_to(workspace_dir).as_posix()
        dispatched.append({"name": dest.name, "workspace_path": rel_ws_path})
        key = f"lib:{orig_path}" if src_type == "library" else artifact_item_key(abs_src)
        record_recent(key=key, source=src_type, path=orig_path, name=abs_src.name, root=base_lib)

    file_lines = "\n".join(f"- `{item['workspace_path']}`" for item in dispatched)
    clean_instruction = (instruction or "").strip()
    if clean_instruction:
        prompt_text = f"{clean_instruction}\n\n[资料库文件（已放入你的办公目录）]\n{file_lines}"
    else:
        prompt_text = (
            f"请阅读我从资料库发给你的以下文件并协助处理：\n{file_lines}\n"
            f"（以上文件均已放入你的办公目录 `resources/library_inbox/`，请直接用相对路径读取。）"
        )

    return {
        "colleague_id": target["id"],
        "colleague_name": target["name"],
        "files": dispatched,
        "prompt_text": prompt_text,
    }
