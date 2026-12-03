"""Filesystem storage, metadata, trash, and provenance tracking for Genesis Library."""

from __future__ import annotations

import json
import logging
import mimetypes
import os
import re
import shutil
import stat
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from jiuwenswarm.common.paths import (
    get_agent_sessions_dir,
    get_agent_teams_dir,
    get_agent_workspace_dir,
    get_default_project_workspace_dir,
    get_jiuwenmate_dir,
    get_profile_data_dir,
    get_user_workspace_dir,
    get_workspace_root_dir,
)

logger = logging.getLogger(__name__)

_KNOWN_ARTIFACTS_LOCK = threading.Lock()
_KNOWN_ARTIFACT_PATHS: set[str] = set()
_VALID_TRASH_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_SYSTEM_STATE_DIR_NAMES = frozenset(
    {
        "auth",
        "config",
        "run",
        "runtime",
        ".updates",
        ".browser",
        ".trace",
        "permission_audit",
        "extension",
        "extension_pkgs",
        "tokenizers",
    }
)
_FORBIDDEN_ARTIFACT_FILENAMES = frozenset(
    {
        ".env",
        "config.yaml",
        "config-gateway.yaml",
        "instances.yaml",
        "team.db",
        "agents.sqlite3",
    }
)


def is_link_entry(path: Path) -> bool:
    """Return True when path is a POSIX symlink or a Windows reparse point (junction)."""
    try:
        info = path.lstat()
    except OSError:
        return False
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0)
        & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    )


def _safe_remove_tree(path: Path) -> None:
    """Delete a directory tree without ever descending through symlinks or junctions."""
    if not path.exists() and not is_link_entry(path):
        return
    if is_link_entry(path):
        if path.is_symlink():
            path.unlink(missing_ok=True)
        else:
            os.rmdir(path)
        return
    if not path.is_dir():
        path.unlink(missing_ok=True)
        return
    for child in list(path.iterdir()):
        _safe_remove_tree(child)
    path.rmdir()


def _is_forbidden_system_path(resolved: Path) -> bool:
    """Reject system-state directories and sensitive runtime files under the data root."""
    if resolved.name.lower() in _FORBIDDEN_ARTIFACT_FILENAMES:
        return True
    try:
        data_root = get_user_workspace_dir().resolve()
    except Exception:  # noqa: BLE001
        return False
    if not resolved.is_relative_to(data_root):
        return False
    try:
        rel_parts = resolved.relative_to(data_root).parts
    except ValueError:
        return False
    if not rel_parts:
        return True
    if rel_parts[0] in _SYSTEM_STATE_DIR_NAMES:
        return True
    # Direct files at the data root (locks, instances.yaml, etc.) are system state.
    if len(rel_parts) == 1:
        return True
    return False


def register_known_artifact_path(path: str | Path) -> None:
    """Register a verified artifact file discovered from session history/assets."""
    raw_path = Path(path)
    if is_link_entry(raw_path):
        return
    try:
        resolved = raw_path.resolve()
    except OSError:
        return
    if _is_forbidden_system_path(resolved):
        return
    with _KNOWN_ARTIFACTS_LOCK:
        _KNOWN_ARTIFACT_PATHS.add(normalize_abs_path(resolved))


def _is_known_artifact_path(candidate: Path) -> bool:
    try:
        resolved = candidate.resolve()
    except OSError:
        return False
    if _is_forbidden_system_path(resolved):
        return False
    norm = normalize_abs_path(resolved)
    with _KNOWN_ARTIFACTS_LOCK:
        return norm in _KNOWN_ARTIFACT_PATHS

_META_FILENAME = ".library_meta.json"
_TRASH_DIRNAME = ".trash"
_MAX_RECENT_ITEMS = 60
_MAX_TEXT_EDIT_BYTES = 2 * 1024 * 1024
_META_LOCK = threading.Lock()
VALID_CATEGORIES = frozenset({"document", "sheet_slide", "media_web", "code", "other"})

_WINDOWS_RESERVED_NAMES = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
)

_FORBIDDEN_NAME_RE = re.compile(r'[\x00-\x1f<>:"/\\|?*]')

_EXT_CATEGORY_MAP: dict[str, tuple[str, str]] = {
    # (file_type, filter_group)
    ".md": ("markdown", "document"),
    ".markdown": ("markdown", "document"),
    ".mdx": ("markdown", "document"),
    ".txt": ("text", "document"),
    ".rtf": ("document", "document"),
    ".doc": ("docx", "document"),
    ".docx": ("docx", "document"),
    ".pdf": ("pdf", "document"),
    ".xls": ("spreadsheet", "sheet_slide"),
    ".xlsx": ("spreadsheet", "sheet_slide"),
    ".xlsm": ("spreadsheet", "sheet_slide"),
    ".csv": ("spreadsheet", "sheet_slide"),
    ".tsv": ("spreadsheet", "sheet_slide"),
    ".ppt": ("presentation", "sheet_slide"),
    ".pptx": ("presentation", "sheet_slide"),
    ".html": ("html", "media_web"),
    ".htm": ("html", "media_web"),
    ".svg": ("image", "media_web"),
    ".png": ("image", "media_web"),
    ".jpg": ("image", "media_web"),
    ".jpeg": ("image", "media_web"),
    ".webp": ("image", "media_web"),
    ".gif": ("image", "media_web"),
    ".bmp": ("image", "media_web"),
    ".ico": ("image", "media_web"),
    ".mp4": ("video", "media_web"),
    ".mov": ("video", "media_web"),
    ".webm": ("video", "media_web"),
    ".mkv": ("video", "media_web"),
    ".mp3": ("audio", "media_web"),
    ".wav": ("audio", "media_web"),
    ".m4a": ("audio", "media_web"),
    ".ogg": ("audio", "media_web"),
    ".py": ("code", "code"),
    ".ts": ("code", "code"),
    ".tsx": ("code", "code"),
    ".js": ("code", "code"),
    ".jsx": ("code", "code"),
    ".json": ("code", "code"),
    ".jsonl": ("code", "code"),
    ".yaml": ("code", "code"),
    ".yml": ("code", "code"),
    ".toml": ("code", "code"),
    ".xml": ("code", "code"),
    ".sql": ("code", "code"),
    ".sh": ("code", "code"),
    ".ps1": ("code", "code"),
    ".css": ("code", "code"),
    ".scss": ("code", "code"),
    ".go": ("code", "code"),
    ".rs": ("code", "code"),
    ".java": ("code", "code"),
    ".c": ("code", "code"),
    ".cpp": ("code", "code"),
    ".h": ("code", "code"),
}

_EDITABLE_TEXT_EXTS = frozenset(
    {
        ".md",
        ".markdown",
        ".mdx",
        ".txt",
        ".json",
        ".yaml",
        ".yml",
        ".toml",
        ".csv",
        ".tsv",
        ".xml",
        ".html",
        ".htm",
        ".css",
        ".js",
        ".ts",
        ".py",
        ".sql",
        ".sh",
    }
)


class LibraryError(Exception):
    """Structured error surfaced as JSON HTTP response."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        super().__init__(message)


def get_library_root() -> Path:
    """Return the user's library root directory under profile workspace."""
    root = (get_workspace_root_dir() / "library").resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _meta_file_path(root: Path | None = None) -> Path:
    base = root or get_library_root()
    return base / _META_FILENAME


def _trash_dir_path(root: Path | None = None) -> Path:
    base = root or get_library_root()
    trash_dir = base / _TRASH_DIRNAME
    trash_dir.mkdir(parents=True, exist_ok=True)
    return trash_dir


def normalize_abs_path(value: str | Path) -> str:
    """Normalize an absolute path for consistent cross-platform keying."""
    raw = str(value).replace("\\", "/")
    if os.name == "nt":
        return raw.lower()
    return raw


def normalize_rel_path(rel_path: str | None) -> str:
    """Normalize a library-relative POSIX path without leading/trailing slashes."""
    if not rel_path:
        return ""
    cleaned = rel_path.replace("\\", "/").strip().strip("/")
    if not cleaned:
        return ""
    parts = [part for part in cleaned.split("/") if part]
    for part in parts:
        if part in {".", ".."} or part in {_META_FILENAME, _TRASH_DIRNAME}:
            raise LibraryError(400, "INVALID_PATH", "Invalid library path.")
    return "/".join(parts)


def validate_entry_name(name: str) -> str:
    """Validate and clean a file or folder name."""
    cleaned = (name or "").strip()
    if not cleaned or cleaned in {".", ".."}:
        raise LibraryError(400, "INVALID_NAME", "Name cannot be empty.")
    if len(cleaned) > 180:
        raise LibraryError(400, "INVALID_NAME", "Name is too long.")
    if _FORBIDDEN_NAME_RE.search(cleaned):
        raise LibraryError(400, "INVALID_NAME", "Name contains forbidden characters.")
    if cleaned.endswith(".") or cleaned.endswith(" "):
        raise LibraryError(400, "INVALID_NAME", "Name cannot end with a dot or space.")
    if cleaned in {_META_FILENAME, _TRASH_DIRNAME}:
        raise LibraryError(400, "INVALID_NAME", "Reserved system name.")
    stem_upper = Path(cleaned).stem.upper()
    if stem_upper in _WINDOWS_RESERVED_NAMES:
        raise LibraryError(400, "INVALID_NAME", "Reserved OS filename.")
    return cleaned


def resolve_library_path(rel_path: str | None, root: Path | None = None) -> tuple[Path, str]:
    """Resolve a library-relative path and enforce containment without following links."""
    base = (root or get_library_root()).resolve()
    norm = normalize_rel_path(rel_path)
    if norm:
        current = base
        for part in norm.split("/"):
            current = current / part
            if is_link_entry(current):
                raise LibraryError(403, "FORBIDDEN_LINK", "Symbolic links are not supported in library.")
        target = current.resolve()
    else:
        target = base
    if not target.is_relative_to(base):
        raise LibraryError(403, "FORBIDDEN_PATH", "Path escapes library root.")
    return target, norm


def classify_file(name: str) -> tuple[str, str]:
    """Return (file_type, filter_group) for a filename."""
    suffix = Path(name).suffix.lower()
    return _EXT_CATEGORY_MAP.get(suffix, ("other", "other"))


def guess_mime_type(name: str) -> str:
    """Guess a MIME type for a filename."""
    suffix = Path(name).suffix.lower()
    if suffix in {".md", ".markdown", ".mdx"}:
        return "text/markdown"
    if suffix == ".jsonl":
        return "application/x-ndjson"
    if suffix == ".ts" or suffix == ".tsx":
        return "text/typescript"
    guessed, _ = mimetypes.guess_type(name)
    return guessed or "application/octet-stream"


def is_editable_text(name: str) -> bool:
    """Return True when the file supports lightweight inline text/Markdown editing."""
    return Path(name).suffix.lower() in _EDITABLE_TEXT_EXTS


def library_item_key(rel_path: str) -> str:
    """Build canonical favorite/recent key for a library item."""
    return f"lib:{normalize_rel_path(rel_path)}"


def artifact_item_key(abs_path: str | Path) -> str:
    """Build canonical favorite/recent key for a task artifact item."""
    return f"art:{normalize_abs_path(abs_path)}"


def _default_meta() -> dict[str, Any]:
    return {
        "version": 1,
        "favorites": {},
        "recent": [],
        "archived_sources": {},
        "category_overrides": {},
        "trash": [],
    }


def load_meta(root: Path | None = None) -> dict[str, Any]:
    """Load library metadata JSON safely."""
    meta_file = _meta_file_path(root)
    with _META_LOCK:
        if not meta_file.exists():
            return _default_meta()
        try:
            raw = json.loads(meta_file.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return _default_meta()
            base = _default_meta()
            for key in ("favorites", "archived_sources", "category_overrides"):
                if isinstance(raw.get(key), dict):
                    base[key] = raw[key]
            for key in ("recent", "trash"):
                if isinstance(raw.get(key), list):
                    base[key] = raw[key]
            return base
        except Exception as exc:  # noqa: BLE001
            logger.warning("[genesis_library] Failed to read metadata: %s", exc)
            return _default_meta()


def _save_meta_unlocked(meta: dict[str, Any], root: Path | None = None) -> None:
    meta_file = _meta_file_path(root)
    meta_file.parent.mkdir(parents=True, exist_ok=True)
    tmp_file = meta_file.with_suffix(".tmp")
    tmp_file.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp_file, meta_file)


def _update_meta(mutator: Any, root: Path | None = None) -> dict[str, Any]:
    meta_file = _meta_file_path(root)
    with _META_LOCK:
        meta = _default_meta()
        if meta_file.exists():
            try:
                raw = json.loads(meta_file.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    for key in ("favorites", "archived_sources", "category_overrides"):
                        if isinstance(raw.get(key), dict):
                            meta[key] = raw[key]
                    for key in ("recent", "trash"):
                        if isinstance(raw.get(key), list):
                            meta[key] = raw[key]
            except Exception as exc:  # noqa: BLE001
                logger.warning("[genesis_library] Failed to read metadata during update: %s", exc)
        mutator(meta)
        _save_meta_unlocked(meta, root=root)
        return meta


def resolve_effective_category(name: str, key: str, meta: dict[str, Any]) -> tuple[str, bool]:
    """Return (effective_category, is_custom_override) for a file."""
    overrides = meta.get("category_overrides", {})
    if isinstance(overrides, dict):
        custom = overrides.get(key)
        if isinstance(custom, str) and custom in VALID_CATEGORIES:
            return custom, True
    _, auto_cat = classify_file(name)
    return auto_cat, False


def compute_category_counts(items: list[dict[str, Any]]) -> dict[str, int]:
    """Count non-directory items per category for chip badges."""
    counts = {
        "all": 0,
        "document": 0,
        "sheet_slide": 0,
        "media_web": 0,
        "code": 0,
        "other": 0,
    }
    for item in items:
        if item.get("is_dir"):
            continue
        counts["all"] += 1
        cat = str(item.get("category") or "other")
        if cat in counts:
            counts[cat] += 1
        else:
            counts["other"] += 1
    return counts


def _is_internal_entry(path: Path) -> bool:
    return path.name in {_META_FILENAME, _TRASH_DIRNAME} or path.name.startswith(".library_")


def _unique_child_path(parent_dir: Path, filename: str) -> Path:
    candidate = parent_dir / filename
    if not candidate.exists():
        return candidate
    stem = Path(filename).stem
    suffix = Path(filename).suffix
    index = 1
    while True:
        next_candidate = parent_dir / f"{stem} ({index}){suffix}"
        if not next_candidate.exists():
            return next_candidate
        index += 1


def _dir_size_and_count(directory: Path) -> tuple[int, int]:
    total_files = 0
    total_bytes = 0
    for dirpath, dirnames, filenames in os.walk(directory, followlinks=False):
        current_dir = Path(dirpath)
        dirnames[:] = [
            d
            for d in dirnames
            if d != _TRASH_DIRNAME
            and not d.startswith(".library_")
            and not is_link_entry(current_dir / d)
        ]
        for fname in filenames:
            if fname == _META_FILENAME or fname.startswith(".library_"):
                continue
            fpath = current_dir / fname
            if is_link_entry(fpath):
                continue
            try:
                total_files += 1
                total_bytes += fpath.stat().st_size
            except OSError:
                continue
    return total_files, total_bytes


def _entry_to_dict(entry: Path, root: Path, meta: dict[str, Any]) -> dict[str, Any]:
    rel_path = entry.relative_to(root).as_posix()
    key = library_item_key(rel_path)
    is_dir = entry.is_dir()
    entry_stat = entry.stat()
    file_type, _ = ("folder", "folder") if is_dir else classify_file(entry.name)
    if is_dir:
        filter_group, category_custom = "folder", False
    else:
        filter_group, category_custom = resolve_effective_category(entry.name, key, meta)
    archived_info = meta.get("archived_sources", {}).get(key)
    child_count: int | None = None
    if is_dir:
        try:
            child_count = sum(
                1 for child in entry.iterdir()
                if not _is_internal_entry(child) and not is_link_entry(child)
            )
        except OSError:
            child_count = 0
    return {
        "key": key,
        "source": "library",
        "name": entry.name,
        "path": rel_path,
        "abs_path": str(entry.resolve()),
        "parent_path": entry.parent.relative_to(root).as_posix() if entry.parent != root else "",
        "is_dir": is_dir,
        "size": 0 if is_dir else entry_stat.st_size,
        "mtime_ms": int(entry_stat.st_mtime * 1000),
        "ctime_ms": int(entry_stat.st_ctime * 1000),
        "file_type": file_type,
        "category": filter_group,
        "category_custom": category_custom,
        "mime_type": "" if is_dir else guess_mime_type(entry.name),
        "editable": False if is_dir else is_editable_text(entry.name),
        "is_favorite": key in meta.get("favorites", {}),
        "child_count": child_count,
        "source_session_id": archived_info.get("session_id") if isinstance(archived_info, dict) else None,
        "source_session_title": archived_info.get("session_title") if isinstance(archived_info, dict) else None,
    }


def _build_folder_tree(directory: Path, root: Path) -> list[dict[str, Any]]:
    nodes: list[dict[str, Any]] = []
    try:
        children = sorted(
            (
                child
                for child in directory.iterdir()
                if not is_link_entry(child) and child.is_dir() and not _is_internal_entry(child)
            ),
            key=lambda p: p.name.lower(),
        )
    except OSError:
        return nodes
    for child in children:
        rel_path = child.relative_to(root).as_posix()
        try:
            item_count = sum(
                1 for item in child.iterdir()
                if not _is_internal_entry(item) and not is_link_entry(item)
            )
        except OSError:
            item_count = 0
        nodes.append(
            {
                "name": child.name,
                "path": rel_path,
                "item_count": item_count,
                "children": _build_folder_tree(child, root),
            }
        )
    return nodes


def _detect_item_origin(source: str, path: str | Path, explicit_origin: str | None = None) -> str:
    """Classify an item's origin into 'library', 'task', or 'colleague'."""
    if explicit_origin in {"library", "task", "colleague"}:
        return explicit_origin
    if source == "library":
        return "library"
    try:
        resolved = Path(path).resolve()
        if resolved.is_relative_to(get_jiuwenmate_dir().resolve()):
            return "colleague"
    except Exception:  # noqa: BLE001
        pass
    return "task"


def get_tree(root: Path | None = None) -> dict[str, Any]:
    """Return folder tree and high-level stats for the sidebar."""
    base = (root or get_library_root()).resolve()
    meta = load_meta(base)
    total_files, total_bytes = _dir_size_and_count(base)
    trash_items = _prune_missing_trash(meta, base)
    valid_favs = 0
    for fav in meta.get("favorites", {}).values():
        if isinstance(fav, dict) and _hydrate_meta_reference(fav, base, meta) is not None:
            valid_favs += 1
    return {
        "library_root": str(base),
        "folders": _build_folder_tree(base, base),
        "stats": {
            "total_files": total_files,
            "total_bytes": total_bytes,
            "favorites_count": valid_favs,
            "trash_count": len(trash_items),
        },
    }


def _safe_trash_bucket(trash_dir: Path, trash_id: str) -> Path | None:
    if not _VALID_TRASH_ID_RE.match(trash_id):
        return None
    bucket = trash_dir / trash_id
    if is_link_entry(bucket):
        return None
    try:
        resolved_trash = trash_dir.resolve()
        resolved_bucket = bucket.resolve()
    except OSError:
        return None
    if not resolved_bucket.is_relative_to(resolved_trash) or resolved_bucket == resolved_trash:
        return None
    return bucket


def _prune_missing_trash(meta: dict[str, Any], root: Path) -> list[dict[str, Any]]:
    trash_dir = _trash_dir_path(root)
    valid: list[dict[str, Any]] = []
    for item in meta.get("trash", []):
        if not isinstance(item, dict):
            continue
        tid = str(item.get("trash_id") or "")
        name = str(item.get("name") or "")
        bucket = _safe_trash_bucket(trash_dir, tid)
        if bucket is None or not name or Path(name).name != name:
            continue
        if (bucket / name).exists():
            valid.append(item)
    return valid


def _matches_query_and_category(item: dict[str, Any], query: str, category: str) -> bool:
    if category and category != "all":
        if item.get("is_dir"):
            return False
        if item.get("category") != category:
            return False
    if query:
        haystack = " ".join(
            [
                str(item.get("name") or ""),
                str(item.get("path") or ""),
                str(item.get("source_session_title") or ""),
            ]
        ).lower()
        if query not in haystack:
            return False
    return True


def list_entries(
    rel_path: str = "",
    view: str = "folder",
    q: str = "",
    category: str = "all",
    origin: str = "all",
    root: Path | None = None,
    allow_path_predicate: Any = None,
) -> dict[str, Any]:
    """List library entries for folder, recent, favorites, or trash views."""
    base = (root or get_library_root()).resolve()
    meta = load_meta(base)
    query = (q or "").strip().lower()
    cat = (category or "all").strip().lower()
    origin_filter = (origin or "all").strip().lower()

    if view == "trash":
        trash_items = _prune_missing_trash(meta, base)
        filtered = [
            item
            for item in sorted(trash_items, key=lambda x: x.get("deleted_at", 0), reverse=True)
            if not query or query in str(item.get("name") or "").lower()
        ]
        return {"view": "trash", "path": "", "items": filtered}

    if view == "recent":
        pre_cat: list[dict[str, Any]] = []
        for rec in meta.get("recent", []):
            if not isinstance(rec, dict):
                continue
            item = _hydrate_meta_reference(rec, base, meta, allow_path_predicate=allow_path_predicate)
            if not item:
                continue
            if origin_filter != "all" and item.get("origin") != origin_filter:
                continue
            if _matches_query_and_category(item, query, "all"):
                item["accessed_at"] = rec.get("accessed_at", item.get("mtime_ms", 0))
                pre_cat.append(item)
        counts = compute_category_counts(pre_cat)
        items = [i for i in pre_cat if _matches_query_and_category(i, "", cat)]
        return {"view": "recent", "path": "", "items": items, "category_counts": counts}

    if view == "favorites":
        pre_cat = []
        favorites = meta.get("favorites", {})
        ordered = sorted(
            favorites.values(),
            key=lambda x: x.get("favorited_at", 0) if isinstance(x, dict) else 0,
            reverse=True,
        )
        for fav in ordered:
            if not isinstance(fav, dict):
                continue
            item = _hydrate_meta_reference(fav, base, meta, allow_path_predicate=allow_path_predicate)
            if not item:
                continue
            if origin_filter != "all" and item.get("origin") != origin_filter:
                continue
            if _matches_query_and_category(item, query, "all"):
                pre_cat.append(item)
        counts = compute_category_counts(pre_cat)
        items = [i for i in pre_cat if _matches_query_and_category(i, "", cat)]
        return {"view": "favorites", "path": "", "items": items, "category_counts": counts}

    target_dir, norm_path = resolve_library_path(rel_path, base)
    if not target_dir.exists() or not target_dir.is_dir():
        raise LibraryError(404, "FOLDER_NOT_FOUND", "Folder does not exist.")

    pre_cat = []
    if query:
        # Recursive search inside current folder when a query is entered.
        for dirpath, dirnames, filenames in os.walk(target_dir, followlinks=False):
            current_dir = Path(dirpath)
            dirnames[:] = [
                d
                for d in dirnames
                if not _is_internal_entry(current_dir / d) and not is_link_entry(current_dir / d)
            ]
            for dname in dirnames:
                dpath = current_dir / dname
                item = _entry_to_dict(dpath, base, meta)
                if _matches_query_and_category(item, query, "all"):
                    pre_cat.append(item)
            for fname in filenames:
                fpath = current_dir / fname
                if _is_internal_entry(fpath) or is_link_entry(fpath):
                    continue
                item = _entry_to_dict(fpath, base, meta)
                if _matches_query_and_category(item, query, "all"):
                    pre_cat.append(item)
    else:
        for child in target_dir.iterdir():
            if _is_internal_entry(child) or is_link_entry(child):
                continue
            pre_cat.append(_entry_to_dict(child, base, meta))

    counts = compute_category_counts(pre_cat)
    items = [i for i in pre_cat if _matches_query_and_category(i, "", cat)]
    items.sort(key=lambda item: (not item["is_dir"], -int(item.get("mtime_ms", 0)), item["name"].lower()))
    return {"view": "folder", "path": norm_path, "items": items, "category_counts": counts}


def _hydrate_meta_reference(
    record: dict[str, Any],
    root: Path,
    meta: dict[str, Any],
    allow_path_predicate: Any = None,
) -> dict[str, Any] | None:
    source = str(record.get("source") or "library")
    path_str = str(record.get("path") or "")
    if not path_str:
        return None
    if source == "library":
        try:
            target, _ = resolve_library_path(path_str, root)
        except LibraryError:
            return None
        if not target.exists():
            return None
        entry = _entry_to_dict(target, root, meta)
        entry["origin"] = "library"
        return entry

    # Task or Digital Employee artifact reference.
    candidate = Path(path_str)
    if is_link_entry(candidate) or not candidate.is_file():
        return None
    try:
        resolved_candidate = candidate.resolve()
    except OSError:
        return None
    if _is_forbidden_system_path(resolved_candidate):
        return None
    allowed = _is_allowed_artifact_path(candidate)
    if not allowed and callable(allow_path_predicate):
        try:
            allowed = bool(allow_path_predicate(resolved_candidate))
        except Exception:  # noqa: BLE001
            allowed = False
    if not allowed:
        return None
    entry_stat = resolved_candidate.stat()
    key = artifact_item_key(resolved_candidate)
    file_type, _ = classify_file(resolved_candidate.name)
    filter_group, category_custom = resolve_effective_category(resolved_candidate.name, key, meta)
    archived_map = get_archived_source_map(root)
    archived_rel = archived_map.get(normalize_abs_path(resolved_candidate))
    origin = _detect_item_origin("artifact", resolved_candidate, record.get("origin"))
    return {
        "key": key,
        "source": "artifact",
        "origin": origin,
        "name": resolved_candidate.name,
        "path": str(resolved_candidate),
        "abs_path": str(resolved_candidate),
        "parent_path": "",
        "is_dir": False,
        "size": entry_stat.st_size,
        "mtime_ms": int(entry_stat.st_mtime * 1000),
        "ctime_ms": int(entry_stat.st_ctime * 1000),
        "file_type": file_type,
        "category": filter_group,
        "category_custom": category_custom,
        "mime_type": guess_mime_type(resolved_candidate.name),
        "editable": False,
        "is_favorite": key in meta.get("favorites", {}),
        "child_count": None,
        "source_session_id": record.get("session_id"),
        "source_session_title": record.get("session_title"),
        "archived_rel_path": archived_rel,
    }


def create_folder(parent_path: str, name: str, root: Path | None = None) -> dict[str, Any]:
    """Create a new folder inside the library."""
    base = (root or get_library_root()).resolve()
    parent_dir, _ = resolve_library_path(parent_path, base)
    if not parent_dir.exists() or not parent_dir.is_dir():
        raise LibraryError(404, "PARENT_NOT_FOUND", "Parent folder does not exist.")
    clean_name = validate_entry_name(name)
    target = parent_dir / clean_name
    if target.exists():
        raise LibraryError(409, "ALREADY_EXISTS", f"'{clean_name}' already exists.")
    target.mkdir(parents=False, exist_ok=False)
    return _entry_to_dict(target, base, load_meta(base))


def create_text_file(
    parent_path: str,
    name: str,
    content: str = "",
    root: Path | None = None,
) -> dict[str, Any]:
    """Create a new Markdown/text document inside the library."""
    base = (root or get_library_root()).resolve()
    parent_dir, _ = resolve_library_path(parent_path, base)
    if not parent_dir.exists() or not parent_dir.is_dir():
        raise LibraryError(404, "PARENT_NOT_FOUND", "Parent folder does not exist.")
    clean_name = validate_entry_name(name)
    if not Path(clean_name).suffix:
        clean_name = f"{clean_name}.md"
    target = _unique_child_path(parent_dir, clean_name)
    target.write_text(content or "", encoding="utf-8")
    item = _entry_to_dict(target, base, load_meta(base))
    record_recent(
        key=item["key"],
        source="library",
        path=item["path"],
        name=item["name"],
        root=base,
    )
    return item


def save_uploaded_file(
    parent_path: str,
    filename: str,
    raw_bytes: bytes,
    category: str | None = None,
    root: Path | None = None,
) -> dict[str, Any]:
    """Persist an uploaded file into the target library folder, honoring optional category."""
    base = (root or get_library_root()).resolve()
    parent_dir, _ = resolve_library_path(parent_path, base)
    if not parent_dir.exists() or not parent_dir.is_dir():
        raise LibraryError(404, "PARENT_NOT_FOUND", "Target folder does not exist.")
    clean_name = validate_entry_name(Path(filename).name)
    target = _unique_child_path(parent_dir, clean_name)
    target.write_bytes(raw_bytes)
    rel_path = target.relative_to(base).as_posix()
    key = library_item_key(rel_path)

    requested_cat = (category or "").strip().lower()
    if requested_cat in VALID_CATEGORIES:
        _, auto_cat = classify_file(target.name)
        if requested_cat != auto_cat:
            _update_meta(
                lambda m: m["category_overrides"].__setitem__(key, requested_cat),
                root=base,
            )

    item = _entry_to_dict(target, base, load_meta(base))
    record_recent(
        key=item["key"],
        source="library",
        path=item["path"],
        name=item["name"],
        root=base,
    )
    return item


def set_item_category(
    key: str,
    category: str | None,
    root: Path | None = None,
) -> dict[str, Any]:
    """Set or clear (reset to auto) a manual category override for a file."""
    base = (root or get_library_root()).resolve()
    clean_key = (key or "").strip()
    if not clean_key:
        raise LibraryError(400, "INVALID_KEY", "Missing item key.")
    clean_cat = (category or "").strip().lower()
    if clean_cat and clean_cat != "auto" and clean_cat not in VALID_CATEGORIES:
        raise LibraryError(400, "INVALID_CATEGORY", f"Unsupported category: {category}")

    def _mutate(meta: dict[str, Any]) -> None:
        if not clean_cat or clean_cat == "auto":
            meta["category_overrides"].pop(clean_key, None)
        else:
            meta["category_overrides"][clean_key] = clean_cat

    _update_meta(_mutate, root=base)
    return {
        "key": clean_key,
        "category": None if (not clean_cat or clean_cat == "auto") else clean_cat,
        "category_custom": bool(clean_cat and clean_cat != "auto"),
    }


def _rewrite_meta_paths(meta: dict[str, Any], old_rel: str, new_rel: str) -> None:
    """Update favorites, recent, and archived_sources when a file or folder moves/renames."""
    old_prefix = f"{old_rel}/"

    def _remap(rel: str) -> str | None:
        if rel == old_rel:
            return new_rel
        if rel.startswith(old_prefix):
            return f"{new_rel}/{rel[len(old_prefix):]}"
        return None

    new_favorites: dict[str, Any] = {}
    for key, val in meta.get("favorites", {}).items():
        if isinstance(val, dict) and val.get("source") == "library":
            remapped = _remap(str(val.get("path") or ""))
            if remapped is not None:
                updated = {**val, "path": remapped, "name": Path(remapped).name}
                new_favorites[library_item_key(remapped)] = updated
                continue
        new_favorites[key] = val
    meta["favorites"] = new_favorites

    for rec in meta.get("recent", []):
        if isinstance(rec, dict) and rec.get("source") == "library":
            remapped = _remap(str(rec.get("path") or ""))
            if remapped is not None:
                rec["path"] = remapped
                rec["key"] = library_item_key(remapped)
                rec["name"] = Path(remapped).name

    new_archived: dict[str, Any] = {}
    for key, val in meta.get("archived_sources", {}).items():
        if key.startswith("lib:"):
            remapped = _remap(key[4:])
            if remapped is not None:
                new_archived[library_item_key(remapped)] = val
                continue
        new_archived[key] = val
    meta["archived_sources"] = new_archived

    new_cat_overrides: dict[str, str] = {}
    for key, val in meta.get("category_overrides", {}).items():
        if key.startswith("lib:"):
            remapped = _remap(key[4:])
            if remapped is not None:
                new_cat_overrides[library_item_key(remapped)] = val
                continue
        new_cat_overrides[key] = val
    meta["category_overrides"] = new_cat_overrides


def rename_entry(rel_path: str, new_name: str, root: Path | None = None) -> dict[str, Any]:
    """Rename an existing file or folder in-place."""
    base = (root or get_library_root()).resolve()
    target, old_rel = resolve_library_path(rel_path, base)
    if not old_rel or not target.exists():
        raise LibraryError(404, "NOT_FOUND", "Item does not exist.")
    clean_name = validate_entry_name(new_name)
    dest = target.parent / clean_name
    if dest.resolve() == target.resolve():
        return _entry_to_dict(target, base, load_meta(base))
    if dest.exists():
        raise LibraryError(409, "ALREADY_EXISTS", f"'{clean_name}' already exists.")
    target.rename(dest)
    new_rel = dest.relative_to(base).as_posix()
    meta = _update_meta(lambda m: _rewrite_meta_paths(m, old_rel, new_rel), root=base)
    return _entry_to_dict(dest, base, meta)


def move_entries(rel_paths: list[str], target_dir: str, root: Path | None = None) -> list[dict[str, Any]]:
    """Move one or more library entries into target_dir."""
    base = (root or get_library_root()).resolve()
    dest_dir, _ = resolve_library_path(target_dir, base)
    if not dest_dir.exists() or not dest_dir.is_dir():
        raise LibraryError(404, "TARGET_NOT_FOUND", "Destination folder does not exist.")
    moved: list[dict[str, Any]] = []
    for rel_path in rel_paths:
        src, old_rel = resolve_library_path(rel_path, base)
        if not old_rel or not src.exists():
            continue
        if src.parent.resolve() == dest_dir.resolve():
            moved.append(_entry_to_dict(src, base, load_meta(base)))
            continue
        if src.is_dir() and (dest_dir.resolve() == src.resolve() or dest_dir.resolve().is_relative_to(src.resolve())):
            raise LibraryError(400, "INVALID_MOVE", "Cannot move a folder into itself.")
        dest = _unique_child_path(dest_dir, src.name)
        shutil.move(str(src), str(dest))
        new_rel = dest.relative_to(base).as_posix()
        meta = _update_meta(lambda m, o=old_rel, n=new_rel: _rewrite_meta_paths(m, o, n), root=base)
        moved.append(_entry_to_dict(dest, base, meta))
    return moved


def move_to_trash(rel_paths: list[str], root: Path | None = None) -> list[dict[str, Any]]:
    """Soft-delete items by moving them into .trash with undo metadata."""
    base = (root or get_library_root()).resolve()
    trash_dir = _trash_dir_path(base)
    records: list[dict[str, Any]] = []
    for rel_path in rel_paths:
        src, old_rel = resolve_library_path(rel_path, base)
        if not old_rel or not src.exists():
            continue
        is_dir = src.is_dir()
        if is_dir:
            _, size = _dir_size_and_count(src)
        else:
            size = src.stat().st_size
        trash_id = uuid.uuid4().hex[:12]
        bucket = trash_dir / trash_id
        bucket.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(bucket / src.name))
        file_type, filter_group = ("folder", "folder") if is_dir else classify_file(src.name)
        records.append(
            {
                "trash_id": trash_id,
                "original_path": old_rel,
                "name": src.name,
                "is_dir": is_dir,
                "size": size,
                "file_type": file_type,
                "category": filter_group,
                "deleted_at": int(time.time() * 1000),
            }
        )

    if records:
        def _record(meta: dict[str, Any]) -> None:
            meta["trash"] = [*records, *meta.get("trash", [])]
            for rec in records:
                old_key = library_item_key(rec["original_path"])
                meta["favorites"].pop(old_key, None)

        _update_meta(_record, root=base)
    return records


def restore_from_trash(trash_ids: list[str], root: Path | None = None) -> list[dict[str, Any]]:
    """Restore trashed items back to their original parent folder (or root)."""
    base = (root or get_library_root()).resolve()
    trash_dir = _trash_dir_path(base)
    id_set = set(trash_ids)
    meta = load_meta(base)
    restored: list[dict[str, Any]] = []
    remaining: list[dict[str, Any]] = []

    for item in meta.get("trash", []):
        if not isinstance(item, dict):
            continue
        tid = str(item.get("trash_id") or "")
        if tid not in id_set:
            remaining.append(item)
            continue
        name = str(item.get("name") or "")
        bucket = _safe_trash_bucket(trash_dir, tid)
        if bucket is None or not name or Path(name).name != name:
            continue
        src = bucket / name
        if is_link_entry(src) or not src.exists():
            continue
        orig_parent = Path(str(item.get("original_path") or "")).parent.as_posix()
        if orig_parent in {".", ""}:
            dest_parent = base
        else:
            try:
                dest_parent, _ = resolve_library_path(orig_parent, base)
                dest_parent.mkdir(parents=True, exist_ok=True)
            except LibraryError:
                dest_parent = base
        dest = _unique_child_path(dest_parent, name)
        shutil.move(str(src), str(dest))
        _safe_remove_tree(bucket)
        restored.append(_entry_to_dict(dest, base, meta))

    _update_meta(lambda m: m.__setitem__("trash", remaining), root=base)
    return restored


def purge_trash(trash_id: str | None = None, root: Path | None = None) -> dict[str, Any]:
    """Permanently delete a single trashed item or empty the entire trash."""
    base = (root or get_library_root()).resolve()
    trash_dir = _trash_dir_path(base)
    meta = load_meta(base)
    removed = 0
    remaining: list[dict[str, Any]] = []
    for item in meta.get("trash", []):
        if not isinstance(item, dict):
            continue
        tid = str(item.get("trash_id") or "")
        if trash_id and tid != trash_id:
            remaining.append(item)
            continue
        bucket = _safe_trash_bucket(trash_dir, tid)
        if bucket is not None:
            _safe_remove_tree(bucket)
        removed += 1
    if not trash_id:
        for child in list(trash_dir.iterdir()):
            _safe_remove_tree(child)
    _update_meta(lambda m: m.__setitem__("trash", remaining), root=base)
    return {"removed": removed}


def toggle_favorite(
    key: str,
    favorite: bool,
    source: str = "library",
    path: str = "",
    name: str = "",
    session_id: str | None = None,
    session_title: str | None = None,
    root: Path | None = None,
) -> dict[str, Any]:
    """Star or unstar a library file or task artifact."""
    base = (root or get_library_root()).resolve()
    clean_key = (key or "").strip()
    if not clean_key:
        raise LibraryError(400, "INVALID_KEY", "Missing item key.")

    def _mutate(meta: dict[str, Any]) -> None:
        if favorite:
            meta["favorites"][clean_key] = {
                "key": clean_key,
                "source": source,
                "path": path,
                "name": name or Path(path).name,
                "session_id": session_id,
                "session_title": session_title,
                "favorited_at": int(time.time() * 1000),
            }
        else:
            meta["favorites"].pop(clean_key, None)

    _update_meta(_mutate, root=base)
    return {"key": clean_key, "is_favorite": favorite}


def record_recent(
    key: str,
    source: str,
    path: str,
    name: str,
    session_id: str | None = None,
    session_title: str | None = None,
    root: Path | None = None,
) -> None:
    """Record a recently accessed item."""
    base = (root or get_library_root()).resolve()
    clean_key = (key or "").strip()
    if not clean_key or not path:
        return

    entry = {
        "key": clean_key,
        "source": source,
        "path": path,
        "name": name or Path(path).name,
        "session_id": session_id,
        "session_title": session_title,
        "accessed_at": int(time.time() * 1000),
    }

    def _mutate(meta: dict[str, Any]) -> None:
        existing = [item for item in meta.get("recent", []) if isinstance(item, dict) and item.get("key") != clean_key]
        meta["recent"] = [entry, *existing[: _MAX_RECENT_ITEMS - 1]]

    _update_meta(_mutate, root=base)


def get_archived_source_map(root: Path | None = None) -> dict[str, str]:
    """Return mapping of normalized artifact abs_path -> archived library rel_path."""
    base = (root or get_library_root()).resolve()
    meta = load_meta(base)
    mapping: dict[str, str] = {}
    for lib_key, info in meta.get("archived_sources", {}).items():
        if not lib_key.startswith("lib:") or not isinstance(info, dict):
            continue
        rel_path = lib_key[4:]
        src_norm = str(info.get("source_path_norm") or "")
        if not src_norm:
            continue
        if (base / rel_path).exists():
            mapping[src_norm] = rel_path
    return mapping


def _registered_project_dirs() -> list[Path]:
    """Read user-registered project directories from workspace projects.json."""
    dirs: list[Path] = []
    candidates = [
        get_agent_workspace_dir() / "projects.json",
        get_workspace_root_dir() / "projects.json",
    ]
    for projects_file in candidates:
        if not projects_file.is_file():
            continue
        try:
            payload = json.loads(projects_file.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        projects = payload.get("projects") if isinstance(payload, dict) else None
        if not isinstance(projects, list):
            continue
        for item in projects:
            if not isinstance(item, dict):
                continue
            raw = str(item.get("project_dir") or "").strip()
            if not raw:
                continue
            try:
                resolved = Path(raw).expanduser().resolve()
                if resolved.is_absolute():
                    dirs.append(resolved)
            except (OSError, RuntimeError):
                continue
    return dirs


def _allowed_artifact_roots() -> list[Path]:
    roots: list[Path] = []
    for getter in (
        get_profile_data_dir,
        get_workspace_root_dir,
        get_agent_sessions_dir,
        get_agent_teams_dir,
        get_agent_workspace_dir,
        get_default_project_workspace_dir,
        get_jiuwenmate_dir,
    ):
        try:
            roots.append(getter().resolve())
        except Exception:  # noqa: BLE001
            continue
    roots.extend(_registered_project_dirs())
    return roots


def _is_allowed_artifact_path(candidate: Path) -> bool:
    if is_link_entry(candidate):
        return False
    try:
        resolved = candidate.resolve()
    except OSError:
        return False
    if _is_forbidden_system_path(resolved):
        return False
    if _is_known_artifact_path(resolved):
        return True
    if any(resolved.is_relative_to(root) for root in _allowed_artifact_roots()):
        return True
    # Lazy fallback: when called directly from chat/preview before Library has been
    # opened in this process, run the mtime-cached session scanners once so genuine
    # session/colleague artifacts living in custom project directories are allowed.
    try:
        from jiuwenswarm.genesis_library.artifact_scanner import scan_all_artifacts
        from jiuwenswarm.genesis_library.colleague_scanner import scan_colleague_artifacts

        scan_all_artifacts()
        scan_colleague_artifacts()
    except Exception:  # noqa: BLE001
        return False
    return _is_known_artifact_path(resolved)


def archive_artifact(
    source_path: str,
    target_dir: str = "",
    session_id: str = "",
    session_title: str = "",
    root: Path | None = None,
) -> dict[str, Any]:
    """Copy a task artifact into the library and record provenance."""
    base = (root or get_library_root()).resolve()
    src = Path(source_path)
    if not src.is_file() or not _is_allowed_artifact_path(src):
        raise LibraryError(404, "ARTIFACT_NOT_FOUND", "Task artifact is unavailable.")
    dest_parent, _ = resolve_library_path(target_dir, base)
    if not dest_parent.exists() or not dest_parent.is_dir():
        raise LibraryError(404, "TARGET_NOT_FOUND", "Target folder does not exist.")
    clean_name = validate_entry_name(src.name)
    dest = _unique_child_path(dest_parent, clean_name)
    shutil.copy2(src, dest)
    new_rel = dest.relative_to(base).as_posix()
    lib_key = library_item_key(new_rel)
    src_resolved = src.resolve()

    def _mutate(meta: dict[str, Any]) -> None:
        meta["archived_sources"][lib_key] = {
            "source_path": str(src_resolved),
            "source_path_norm": normalize_abs_path(src_resolved),
            "session_id": session_id or None,
            "session_title": session_title or None,
            "archived_at": int(time.time() * 1000),
        }

    meta = _update_meta(_mutate, root=base)
    item = _entry_to_dict(dest, base, meta)
    record_recent(
        key=item["key"],
        source="library",
        path=item["path"],
        name=item["name"],
        session_id=session_id or None,
        session_title=session_title or None,
        root=base,
    )
    return item


_FORBIDDEN_LOCAL_OPEN_SUFFIXES = frozenset(
    {
        ".exe",
        ".msi",
        ".bat",
        ".cmd",
        ".ps1",
        ".vbs",
        ".vbe",
        ".wsf",
        ".wsh",
        ".hta",
        ".scr",
        ".com",
        ".pif",
        ".lnk",
        ".reg",
        ".app",
        ".command",
        ".sh",
        ".dmg",
        ".pkg",
        ".jar",
    }
)


def resolve_readable_file(
    source: str,
    path: str,
    root: Path | None = None,
    allow_path_predicate: Any = None,
) -> Path:
    """Resolve and validate a readable file from either library or allowed task artifacts."""
    base = (root or get_library_root()).resolve()
    if source == "library":
        target, norm = resolve_library_path(path, base)
        if not norm or not target.is_file():
            raise LibraryError(404, "FILE_NOT_FOUND", "File does not exist.")
        return target
    if source == "artifact":
        candidate = Path(path)
        if is_link_entry(candidate):
            raise LibraryError(403, "ARTIFACT_FORBIDDEN", "Symbolic links are not supported.")
        if not candidate.is_file():
            raise LibraryError(404, "ARTIFACT_NOT_FOUND", "Artifact file not found.")
        resolved_candidate = candidate.resolve()
        if _is_forbidden_system_path(resolved_candidate):
            raise LibraryError(403, "ARTIFACT_FORBIDDEN", "Artifact file is outside allowed directories.")
        allowed = _is_allowed_artifact_path(candidate)
        if not allowed and callable(allow_path_predicate):
            try:
                allowed = bool(allow_path_predicate(resolved_candidate))
            except Exception:  # noqa: BLE001
                allowed = False
        if not allowed:
            raise LibraryError(403, "ARTIFACT_FORBIDDEN", "Artifact file is outside allowed directories.")
        return resolved_candidate
    raise LibraryError(400, "INVALID_SOURCE", "Unsupported file source.")


def read_text_content(
    source: str,
    path: str,
    root: Path | None = None,
    allow_path_predicate: Any = None,
) -> dict[str, Any]:
    """Read UTF-8 text content of a library or artifact file for inline editing."""
    target = resolve_readable_file(source, path, root=root, allow_path_predicate=allow_path_predicate)
    size = target.stat().st_size
    if size > _MAX_TEXT_EDIT_BYTES:
        raise LibraryError(413, "FILE_TOO_LARGE", "File exceeds inline editor size limit (2 MB).")
    raw = target.read_bytes()
    try:
        content = raw.decode("utf-8")
    except UnicodeDecodeError:
        content = raw.decode("utf-8", errors="replace")
    return {
        "name": target.name,
        "size": size,
        "mtime_ms": int(target.stat().st_mtime * 1000),
        "content": content,
        "editable": source == "library" and is_editable_text(target.name),
    }


def write_text_content(rel_path: str, content: str, root: Path | None = None) -> dict[str, Any]:
    """Save edited Markdown/text content back to a library file."""
    base = (root or get_library_root()).resolve()
    target, norm = resolve_library_path(rel_path, base)
    if not norm or not target.is_file():
        raise LibraryError(404, "FILE_NOT_FOUND", "File does not exist.")
    if not is_editable_text(target.name):
        raise LibraryError(400, "NOT_EDITABLE", "This file type cannot be edited inline.")
    encoded = content.encode("utf-8")
    if len(encoded) > _MAX_TEXT_EDIT_BYTES:
        raise LibraryError(413, "FILE_TOO_LARGE", "Content exceeds inline editor size limit (2 MB).")
    target.write_bytes(encoded)
    item = _entry_to_dict(target, base, load_meta(base))
    record_recent(key=item["key"], source="library", path=item["path"], name=item["name"], root=base)
    return item


def reveal_in_explorer(
    source: str,
    path: str,
    root: Path | None = None,
    allow_path_predicate: Any = None,
) -> dict[str, Any]:
    """Open the containing directory in the local OS file manager."""
    base = (root or get_library_root()).resolve()
    if source == "library":
        target, _ = resolve_library_path(path, base)
        if not target.exists():
            raise LibraryError(404, "NOT_FOUND", "Target does not exist.")
    elif source == "artifact":
        target = resolve_readable_file(
            "artifact",
            path,
            root=base,
            allow_path_predicate=allow_path_predicate,
        )
    else:
        raise LibraryError(400, "INVALID_SOURCE", "Unsupported source.")

    try:
        if sys.platform == "win32":
            win_target = os.path.normpath(str(target))
            if target.is_dir():
                os.startfile(win_target)  # type: ignore[attr-defined]
            else:
                subprocess.Popen(["explorer", f"/select,{win_target}"])
        elif sys.platform == "darwin":
            if target.is_dir():
                subprocess.Popen(["open", str(target)])
            else:
                subprocess.Popen(["open", "-R", str(target)])
        else:
            folder = target if target.is_dir() else target.parent
            subprocess.Popen(["xdg-open", str(folder)])
    except Exception as exc:  # noqa: BLE001
        raise LibraryError(500, "REVEAL_FAILED", f"Failed to open file manager: {exc}") from exc
    return {"ok": True, "path": str(target)}


def open_in_default_app(
    source: str,
    path: str,
    root: Path | None = None,
    allow_path_predicate: Any = None,
) -> dict[str, Any]:
    """Open a validated local document/artifact in the OS default application."""
    target = resolve_readable_file(
        source,
        path,
        root=root,
        allow_path_predicate=allow_path_predicate,
    )
    if target.suffix.lower() in _FORBIDDEN_LOCAL_OPEN_SUFFIXES:
        raise LibraryError(
            403,
            "EXECUTABLE_OPEN_BLOCKED",
            "Executable files cannot be launched directly from preview.",
        )

    try:
        if sys.platform == "win32":
            os.startfile(str(target))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(target)])
        else:
            subprocess.Popen(["xdg-open", str(target)])
    except Exception as exc:  # noqa: BLE001
        raise LibraryError(500, "OPEN_FAILED", f"Failed to open file locally: {exc}") from exc
    return {"ok": True, "path": str(target)}
