"""Read-only incremental scanner aggregating task artifacts across all sessions.

Distinguishes final user-facing deliverables from intermediate working files
(scratch scripts, raw extractions, per-member drafts) using runtime signals:
1. Explicit delivery via ``send_file_to_user`` (``event_type == "chat.file"``).
2. Canonical workspace directory layout (``outputs/`` vs ``work/``).
3. Lightweight scratch filename heuristics for undelivered files.
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from jiuwenswarm.common.paths import get_agent_sessions_dir, get_agent_teams_dir
from jiuwenswarm.common.projectless_workspace import get_registered_projectless_task_root
from jiuwenswarm.genesis_library.storage import (
    _is_forbidden_system_path,
    artifact_item_key,
    classify_file,
    compute_category_counts,
    get_archived_source_map,
    guess_mime_type,
    is_link_entry,
    load_meta,
    normalize_abs_path,
    register_known_artifact_path,
    resolve_effective_category,
)

logger = logging.getLogger(__name__)

ROLE_DELIVERABLE = "deliverable"
ROLE_INTERMEDIATE = "intermediate"

_NOISE_NAMES = frozenset(
    {
        ".DS_Store",
        "Thumbs.db",
        "desktop.ini",
        "metadata.json",
        "history.jsonl",
        "session_assets.json",
        "client_capabilities.json",
        "client_state.json",
    }
)
_NOISE_SUFFIXES = frozenset({".tmp", ".temp", ".pyc", ".pyo", ".lock", ".swp", ".bak"})
_NOISE_DIR_NAMES = frozenset({"__pycache__", "node_modules", ".git", ".venv", ".pytest_cache"})

# Directories inside a managed task workspace that semantically denote
# intermediate working storage vs. final deliverable storage.
_WORK_DIR_NAMES = frozenset({"work"})
_OUTPUTS_DIR_NAMES = frozenset({"outputs", "deliverables"})
_TASK_CHAT_DIR_RE = re.compile(r"^chat-\d+$", re.IGNORECASE)

# History event types that represent tool arguments/raw tool results or user inputs
# rather than assistant-delivered artifacts.
_IGNORED_HISTORY_EVENT_TYPES = frozenset(
    {
        "chat.tool_call",
        "chat.tool_result",
        "chat.user",
        "chat.input",
        "chat.llm_call_start",
        "context.usage",
    }
)

# Conservative heuristics applied ONLY to undelivered files (never overrides chat.file).
_SCRATCH_NAME_PREFIX_RE = re.compile(
    r"^(?:raw|tmp|temp|scratch|debug|wip|draft|intermediate)[_\-.]",
    re.IGNORECASE,
)
_SCRATCH_SCRIPT_RE = re.compile(
    r"^(?:extract|docx_extract|pdf_extract|text_extract|parse|convert|scrape|fetch|clean|preprocess|helper|runner|test|debug|tmp|temp|scratch)(?:[_\-][\w\-]*)?\.(?:py|sh|ps1|bat|cmd|js|mjs|cjs|ts)$",
    re.IGNORECASE,
)
_SCRATCH_SUFFIX_RE = re.compile(
    r"[_\-.](?:extract|extracted|raw|tmp|temp|scratch|draft|wip)\.(?:py|sh|ps1|bat|cmd|js|ts|txt|log)$",
    re.IGNORECASE,
)

_CACHE_LOCK = threading.Lock()
# session_id -> (signature_tuple, session_meta_dict, list_of_raw_artifact_dicts)
_SESSION_CACHE: dict[str, tuple[tuple[int, ...], dict[str, Any], list[dict[str, Any]]]] = {}


@dataclass
class _CandidateRecord:
    raw_path: str
    ts: int
    sources: set[str] = field(default_factory=set)


def _is_noise_file(path: Path) -> bool:
    name = path.name
    if not name or name.startswith(".") or name in _NOISE_NAMES:
        return True
    if path.suffix.lower() in _NOISE_SUFFIXES:
        return True
    if any(part in _NOISE_DIR_NAMES for part in path.parts):
        return True
    return False


def _has_work_ancestor(path: Path) -> bool:
    """Return True only when *path* lies inside a managed task ``work/`` directory.

    Avoids matching unrelated host directories such as ``D:\\Work\\...`` or ``/tmp/...``.
    """
    parent_parts = [part.lower() for part in path.parts[:-1]]
    for idx, part in enumerate(parent_parts):
        if part not in _WORK_DIR_NAMES or idx == 0:
            continue
        prev = parent_parts[idx - 1]
        if _TASK_CHAT_DIR_RE.match(prev):
            return True
        if idx >= 2 and parent_parts[idx - 2] == "team-workspace" and prev == "artifacts":
            return True
    return False


def _has_outputs_ancestor(path: Path) -> bool:
    """Return True only when *path* lies inside a managed task ``outputs/`` directory."""
    parent_parts = [part.lower() for part in path.parts[:-1]]
    for idx, part in enumerate(parent_parts):
        if part not in _OUTPUTS_DIR_NAMES or idx == 0:
            continue
        prev = parent_parts[idx - 1]
        if _TASK_CHAT_DIR_RE.match(prev):
            return True
        if idx >= 2 and parent_parts[idx - 2] == "team-workspace" and prev == "artifacts":
            return True
    return False


def _looks_like_scratch_filename(filename: str) -> bool:
    """Detect obvious temporary extraction scripts or raw scratch outputs."""
    name = filename.strip()
    if not name:
        return False
    if _SCRATCH_NAME_PREFIX_RE.search(name):
        return True
    if _SCRATCH_SCRIPT_RE.match(name):
        return True
    if _SCRATCH_SUFFIX_RE.search(name):
        return True
    return False


def _file_mtime_ns(path: Path) -> int:
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return 0


def _dir_tree_signature(root: Path | None) -> int:
    """Compute a lightweight mtime signature across a task directory's top levels."""
    if root is None or not root.is_dir() or is_link_entry(root):
        return 0
    latest = _file_mtime_ns(root)
    try:
        # Check up to 3 levels deep (e.g., artifacts/<date>/chat-n/{outputs,work/<member>})
        # so new deliverables or working files invalidate the cache promptly.
        for dirpath, dirnames, _ in os.walk(root, followlinks=False):
            current = Path(dirpath)
            rel_depth = len(current.relative_to(root).parts)
            latest = max(latest, _file_mtime_ns(current))
            if rel_depth >= 4:
                dirnames[:] = []
                continue
            dirnames[:] = [
                d
                for d in dirnames
                if d not in _NOISE_DIR_NAMES
                and not d.startswith(".")
                and not is_link_entry(current / d)
            ]
    except OSError:
        pass
    return latest


def _read_session_metadata(session_dir: Path) -> dict[str, Any]:
    meta_file = session_dir / "metadata.json"
    session_id = session_dir.name
    fallback = {
        "session_id": session_id,
        "title": session_id,
        "updated_at": int(_file_mtime_ns(session_dir) / 1_000_000),
        "project_name": None,
        "team_name": None,
        "mode": None,
    }
    if not meta_file.is_file():
        return fallback
    try:
        raw = json.loads(meta_file.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return fallback
    except Exception:  # noqa: BLE001
        return fallback

    title = (
        str(raw.get("title") or "").strip()
        or str(raw.get("name") or "").strip()
        or str(raw.get("summary") or "").strip()
        or session_id
    )
    updated_raw = raw.get("updated_at") or raw.get("last_active_at") or raw.get("created_at")
    updated_ms = _parse_timestamp_ms(updated_raw) or fallback["updated_at"]
    project_name = str(raw.get("project_name") or "").strip() or None
    if not project_name and isinstance(raw.get("project_dir"), str) and raw["project_dir"].strip():
        project_name = Path(raw["project_dir"].strip()).name or None

    return {
        "session_id": session_id,
        "title": title,
        "updated_at": updated_ms,
        "project_name": project_name,
        "team_name": str(raw.get("team_name") or "").strip() or None,
        "mode": str(raw.get("mode") or "").strip() or None,
    }


def _parse_timestamp_ms(value: Any) -> int:
    if isinstance(value, (int, float)) and value > 0:
        return int(value * 1000) if value < 10_000_000_000 else int(value)
    if isinstance(value, str) and value.strip():
        text = value.strip()
        try:
            num = float(text)
            return int(num * 1000) if num < 10_000_000_000 else int(num)
        except ValueError:
            pass
        try:
            from datetime import datetime

            iso = text[:-1] + "+00:00" if text.endswith("Z") else text
            return int(datetime.fromisoformat(iso).timestamp() * 1000)
        except ValueError:
            return 0
    return 0


def _resolve_event_type(obj: dict[str, Any]) -> str:
    direct = str(obj.get("event_type") or obj.get("event") or obj.get("type") or "").strip().lower()
    if direct:
        return direct
    payload = obj.get("payload")
    if isinstance(payload, dict):
        nested = str(
            payload.get("event_type") or payload.get("event") or payload.get("type") or ""
        ).strip().lower()
        if nested:
            return nested
    return ""


def _extract_file_candidates_from_obj(obj: Any, results: list[tuple[str, int, str]]) -> None:
    """Extract file path candidates and their provenance from a history.jsonl event record."""
    if not isinstance(obj, dict):
        return
    role = str(obj.get("role") or "").strip().lower()
    # Never treat user-uploaded input attachments as AI-generated task artifacts.
    if role == "user":
        return

    event_type = _resolve_event_type(obj)
    if event_type in _IGNORED_HISTORY_EVENT_TYPES:
        return

    source_kind = "chat_file" if event_type == "chat.file" else "history_other"
    event_ts = _parse_timestamp_ms(obj.get("timestamp") or obj.get("created_at") or obj.get("ts"))

    def _visit(node: Any) -> None:
        if isinstance(node, list):
            for elem in node:
                _visit(elem)
            return
        if not isinstance(node, dict):
            return
        for list_key in ("files", "fileItems", "file_items", "artifacts"):
            items = node.get(list_key)
            if isinstance(items, list):
                for entry in items:
                    if isinstance(entry, dict):
                        fpath = entry.get("path") or entry.get("file_path")
                        if isinstance(fpath, str) and fpath.strip():
                            results.append((fpath.strip(), event_ts, source_kind))
        for nested_key in ("payload", "data", "message", "content"):
            nested = node.get(nested_key)
            if isinstance(nested, (dict, list)):
                _visit(nested)

    _visit(obj)


def _find_session_team_task_roots(team_artifacts_dir: Path, session_id: str) -> list[Path]:
    """Locate task subdirectories belonging to *session_id* under team-workspace/artifacts."""
    matched: list[Path] = []
    try:
        # Layout: <artifacts>/<YYYY-MM-DD>/chat-<n>/.session_id
        for date_dir in team_artifacts_dir.iterdir():
            if not date_dir.is_dir() or date_dir.name.startswith(".") or is_link_entry(date_dir):
                continue
            marker = date_dir / ".session_id"
            if marker.is_file():
                try:
                    if marker.read_text(encoding="utf-8", errors="ignore").strip() == session_id:
                        matched.append(date_dir)
                except OSError:
                    pass
                continue
            for chat_dir in date_dir.iterdir():
                if not chat_dir.is_dir() or chat_dir.name.startswith(".") or is_link_entry(chat_dir):
                    continue
                chat_marker = chat_dir / ".session_id"
                if chat_marker.is_file():
                    try:
                        if chat_marker.read_text(encoding="utf-8", errors="ignore").strip() == session_id:
                            matched.append(chat_dir)
                    except OSError:
                        pass
    except OSError:
        return []
    return matched


def _walk_workspace_files(
    scan_root: Path,
    results: list[tuple[str, int, str]],
    *,
    default_source: str = "dir_artifacts_root",
) -> None:
    """Walk a task/artifacts directory and classify files by ``work/`` vs ``outputs/``."""
    if not scan_root.is_dir() or is_link_entry(scan_root):
        return
    for dirpath, dirnames, filenames in os.walk(scan_root, followlinks=False):
        current_dir = Path(dirpath)
        dirnames[:] = [
            d
            for d in dirnames
            if d not in _NOISE_DIR_NAMES
            and not d.startswith(".")
            and not is_link_entry(current_dir / d)
        ]
        try:
            rel_parts = [p.lower() for p in current_dir.relative_to(scan_root).parts]
        except ValueError:
            rel_parts = []
        if any(part in _WORK_DIR_NAMES for part in rel_parts):
            dir_source = "dir_work"
        elif any(part in _OUTPUTS_DIR_NAMES for part in rel_parts):
            dir_source = "dir_outputs"
        else:
            dir_source = default_source

        for fname in filenames:
            child = current_dir / fname
            if is_link_entry(child) or _is_noise_file(child):
                continue
            if child.is_file():
                results.append((str(child), int(_file_mtime_ns(child) / 1_000_000), dir_source))


def _resolve_projectless_root(session_id: str, *, allow_lookup: bool) -> Path | None:
    if not allow_lookup:
        return None
    try:
        root = get_registered_projectless_task_root(session_id)
    except Exception:  # noqa: BLE001
        return None
    if root is None or not root.is_dir() or is_link_entry(root):
        return None
    return root


def _classify_session_candidates(
    entries: dict[str, tuple[Path, os.stat_result, _CandidateRecord]],
) -> dict[str, str]:
    """Assign each verified file in a session to ``deliverable`` or ``intermediate``."""
    has_explicit_delivery = any("chat_file" in rec.sources for _, _, rec in entries.values())
    roles: dict[str, str] = {}

    for norm_key, (resolved, _st, rec) in entries.items():
        sources = rec.sources
        if "chat_file" in sources:
            roles[norm_key] = ROLE_DELIVERABLE
            continue

        in_work = "dir_work" in sources or _has_work_ancestor(resolved)
        in_outputs = "dir_outputs" in sources or _has_outputs_ancestor(resolved)

        if in_work:
            roles[norm_key] = ROLE_INTERMEDIATE
            continue

        if has_explicit_delivery:
            # Session already explicitly delivered final files via send_file_to_user.
            # Keep generated media assets (images/audio/video) as deliverables, while
            # treating remaining un-delivered workspace drafts/scripts as intermediate.
            if "session_asset" in sources and not _looks_like_scratch_filename(resolved.name):
                roles[norm_key] = ROLE_DELIVERABLE
            else:
                roles[norm_key] = ROLE_INTERMEDIATE
            continue

        # No explicit chat.file delivery in this session: rely on canonical outputs/ layout
        # and conservative scratch filename filtering.
        if in_outputs:
            roles[norm_key] = (
                ROLE_INTERMEDIATE if _looks_like_scratch_filename(resolved.name) else ROLE_DELIVERABLE
            )
            continue

        if "session_asset" in sources:
            roles[norm_key] = ROLE_DELIVERABLE
            continue

        roles[norm_key] = (
            ROLE_INTERMEDIATE if _looks_like_scratch_filename(resolved.name) else ROLE_DELIVERABLE
        )

    # Safeguard: if a session has no deliverables at all, but does have files explicitly
    # placed under ``outputs/`` (e.g., user asked specifically for a helper script),
    # promote those ``outputs/`` files back to deliverables.
    if roles and not any(role == ROLE_DELIVERABLE for role in roles.values()):
        for norm_key, (resolved, _st, rec) in entries.items():
            if "dir_outputs" in rec.sources or _has_outputs_ancestor(resolved):
                roles[norm_key] = ROLE_DELIVERABLE

    return roles


def _scan_session(
    session_dir: Path,
    teams_root: Path | None,
    *,
    allow_projectless_lookup: bool = True,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    session_id = session_dir.name
    meta_file = session_dir / "metadata.json"
    history_file = session_dir / "history.jsonl"
    assets_file = session_dir / "session_assets.json"
    base_sig = (
        _file_mtime_ns(meta_file),
        _file_mtime_ns(history_file),
        _file_mtime_ns(assets_file),
    )

    projectless_root = _resolve_projectless_root(session_id, allow_lookup=allow_projectless_lookup)

    with _CACHE_LOCK:
        cached = _SESSION_CACHE.get(session_id)
    if cached and cached[0][:3] == base_sig:
        cached_meta = cached[1]
        cached_team = cached_meta.get("team_name") or f"jiuwen_team_{session_id}"
        cached_team_dir = (
            teams_root / cached_team / "team-workspace" / "artifacts"
            if teams_root and teams_root.is_dir()
            else None
        )
        full_sig = base_sig + (
            _dir_tree_signature(cached_team_dir),
            _dir_tree_signature(projectless_root),
        )
        if cached[0] == full_sig:
            return cached[1], cached[2]

    session_meta = _read_session_metadata(session_dir)
    team_name = session_meta.get("team_name") or f"jiuwen_team_{session_id}"
    team_artifacts_dir = (
        teams_root / team_name / "team-workspace" / "artifacts"
        if teams_root and teams_root.is_dir()
        else None
    )
    signature = base_sig + (
        _dir_tree_signature(team_artifacts_dir),
        _dir_tree_signature(projectless_root),
    )

    raw_candidates: list[tuple[str, int, str]] = []

    if history_file.is_file():
        try:
            with history_file.open("r", encoding="utf-8", errors="ignore") as fh:
                for line in fh:
                    if "path" not in line and "file" not in line and "artifact" not in line:
                        continue
                    try:
                        record = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    _extract_file_candidates_from_obj(record, raw_candidates)
        except OSError as exc:
            logger.debug("[genesis_library] Skip unreadable history for %s: %s", session_id, exc)

    if assets_file.is_file():
        try:
            raw_assets = json.loads(assets_file.read_text(encoding="utf-8"))
            items = raw_assets.get("assets") if isinstance(raw_assets, dict) else None
            if isinstance(items, list):
                for asset in items:
                    if not isinstance(asset, dict):
                        continue
                    if asset.get("source") != "generated":
                        continue
                    fpath = str(asset.get("path") or "").strip()
                    if fpath:
                        ts = _parse_timestamp_ms(asset.get("created_at"))
                        raw_candidates.append((fpath, ts, "session_asset"))
        except Exception:  # noqa: BLE001
            pass

    if team_artifacts_dir and team_artifacts_dir.is_dir() and not is_link_entry(team_artifacts_dir):
        matched_roots = _find_session_team_task_roots(team_artifacts_dir, session_id)
        if matched_roots:
            for task_root in matched_roots:
                _walk_workspace_files(task_root, raw_candidates)
        else:
            _walk_workspace_files(team_artifacts_dir, raw_candidates)

    if projectless_root is not None:
        _walk_workspace_files(projectless_root, raw_candidates)

    verified: dict[str, tuple[Path, os.stat_result, _CandidateRecord]] = {}
    for raw_path, event_ts, source_kind in raw_candidates:
        candidate = Path(raw_path)
        if is_link_entry(candidate) or not candidate.is_file() or _is_noise_file(candidate):
            continue
        try:
            resolved = candidate.resolve()
            if _is_forbidden_system_path(resolved):
                continue
            st = resolved.stat()
        except OSError:
            continue
        norm_key = normalize_abs_path(resolved)
        mtime_ms = int(st.st_mtime * 1000)
        ts = max(event_ts, mtime_ms)
        existing = verified.get(norm_key)
        if existing is None:
            rec = _CandidateRecord(raw_path=str(resolved), ts=ts, sources={source_kind})
            verified[norm_key] = (resolved, st, rec)
        else:
            existing[2].sources.add(source_kind)
            if ts > existing[2].ts:
                existing[2].ts = ts

    roles = _classify_session_candidates(verified)

    items_list: list[dict[str, Any]] = []
    for norm_key, (resolved, st, rec) in verified.items():
        file_type, filter_group = classify_file(resolved.name)
        register_known_artifact_path(resolved)
        items_list.append(
            {
                "key": artifact_item_key(resolved),
                "source": "artifact",
                "artifact_role": roles.get(norm_key, ROLE_DELIVERABLE),
                "name": resolved.name,
                "path": str(resolved),
                "abs_path": str(resolved),
                "abs_path_norm": norm_key,
                "size": st.st_size,
                "mtime_ms": rec.ts,
                "file_type": file_type,
                "category": filter_group,
                "mime_type": guess_mime_type(resolved.name),
                "editable": False,
                "source_session_id": session_id,
                "source_session_title": session_meta["title"],
                "project_name": session_meta["project_name"],
            }
        )

    items_list.sort(
        key=lambda x: (0 if x["artifact_role"] == ROLE_DELIVERABLE else 1, -x["mtime_ms"])
    )
    with _CACHE_LOCK:
        _SESSION_CACHE[session_id] = (signature, session_meta, items_list)
    return session_meta, items_list


def scan_all_artifacts(
    q: str = "",
    category: str = "all",
    favorites_only: bool = False,
    include_intermediate: bool = False,
    sessions_dir: Path | None = None,
    teams_dir: Path | None = None,
    library_root: Path | None = None,
) -> dict[str, Any]:
    """Scan all sessions and return both task-grouped and flat artifact views."""
    sessions_base = sessions_dir or get_agent_sessions_dir()
    teams_base = teams_dir or get_agent_teams_dir()
    allow_projectless_lookup = sessions_dir is None
    meta = load_meta(library_root)
    favorites = meta.get("favorites", {})
    archived_map = get_archived_source_map(library_root)

    query = (q or "").strip().lower()
    cat = (category or "all").strip().lower()
    # When searching or viewing favorites, always surface matching intermediate files
    # so users never lose access to starred or searched working drafts.
    expand_intermediate_scope = include_intermediate or bool(query) or favorites_only

    groups: list[dict[str, Any]] = []
    flat_items: list[dict[str, Any]] = []
    pre_cat_items: list[dict[str, Any]] = []
    deliverable_total = 0
    intermediate_total = 0

    if sessions_base.is_dir():
        session_dirs = [p for p in sessions_base.iterdir() if p.is_dir() and not p.name.startswith(".")]
    else:
        session_dirs = []

    for sdir in session_dirs:
        session_meta, raw_items = _scan_session(
            sdir,
            teams_base,
            allow_projectless_lookup=allow_projectless_lookup,
        )
        if not raw_items:
            continue

        group_deliverables: list[dict[str, Any]] = []
        group_intermediates: list[dict[str, Any]] = []

        for raw in raw_items:
            register_known_artifact_path(raw["abs_path"])
            role = raw.get("artifact_role", ROLE_DELIVERABLE)
            if role == ROLE_INTERMEDIATE:
                intermediate_total += 1
            else:
                deliverable_total += 1

            key = raw["key"]
            is_fav = key in favorites
            archived_rel = archived_map.get(raw["abs_path_norm"])
            eff_cat, cat_custom = resolve_effective_category(raw["name"], key, meta)
            enriched = {
                **raw,
                "artifact_role": role,
                "category": eff_cat,
                "category_custom": cat_custom,
                "is_dir": False,
                "is_favorite": is_fav,
                "archived_rel_path": archived_rel,
            }
            if favorites_only and not is_fav:
                continue
            if query:
                haystack = " ".join(
                    [
                        enriched["name"],
                        str(enriched.get("source_session_title") or ""),
                        str(enriched.get("project_name") or ""),
                    ]
                ).lower()
                if query not in haystack:
                    continue

            if role == ROLE_DELIVERABLE or expand_intermediate_scope:
                pre_cat_items.append(enriched)

            if cat and cat != "all" and enriched["category"] != cat:
                continue

            if role == ROLE_INTERMEDIATE:
                group_intermediates.append(enriched)
            else:
                group_deliverables.append(enriched)

        show_group = bool(group_deliverables) or (
            expand_intermediate_scope and bool(group_intermediates)
        )
        if not show_group:
            continue

        group_deliverables.sort(key=lambda item: item["mtime_ms"], reverse=True)
        group_intermediates.sort(key=lambda item: item["mtime_ms"], reverse=True)

        flat_items.extend(group_deliverables)
        if expand_intermediate_scope:
            flat_items.extend(group_intermediates)

        visible_for_ts = group_deliverables or group_intermediates
        latest_ts = max(item["mtime_ms"] for item in visible_for_ts)
        groups.append(
            {
                "session_id": session_meta["session_id"],
                "title": session_meta["title"],
                "project_name": session_meta["project_name"],
                "mode": session_meta["mode"],
                "updated_at": max(session_meta["updated_at"], latest_ts),
                "deliverable_count": len(group_deliverables),
                "intermediate_count": len(group_intermediates),
                "items": group_deliverables,
                "intermediate_items": group_intermediates,
            }
        )

    groups.sort(key=lambda g: g["updated_at"], reverse=True)
    flat_items.sort(key=lambda item: item["mtime_ms"], reverse=True)
    total_count = (
        deliverable_total + intermediate_total if include_intermediate else deliverable_total
    )
    return {
        "total_count": total_count,
        "deliverable_count": deliverable_total,
        "intermediate_count": intermediate_total,
        "filtered_count": len(flat_items),
        "category_counts": compute_category_counts(pre_cat_items),
        "groups": groups,
        "items": flat_items,
    }


def clear_scanner_cache() -> None:
    """Clear the in-memory session scan cache (useful for tests)."""
    with _CACHE_LOCK:
        _SESSION_CACHE.clear()
