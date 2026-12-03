"""Prepare library files or folders for seamless attachment into chat conversations."""

from __future__ import annotations

import base64
import os
from pathlib import Path
from typing import Any

from jiuwenswarm.genesis_library.storage import (
    LibraryError,
    artifact_item_key,
    get_library_root,
    guess_mime_type,
    is_link_entry,
    library_item_key,
    record_recent,
    resolve_library_path,
    resolve_readable_file,
)

_IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"})
_MAX_IMAGE_INLINE_BYTES = 15 * 1024 * 1024
_MAX_DIRECT_FOLDER_FILES = 5
_MAX_FOLDER_CONTEXT_LISTING = 80


def _build_local_file_pick(file_path: Path) -> dict[str, Any]:
    stat = file_path.stat()
    size = stat.st_size
    mime_type = guess_mime_type(file_path.name)
    is_image = file_path.suffix.lower() in _IMAGE_EXTS
    pick: dict[str, Any] = {
        "path": str(file_path.resolve()),
        "filename": file_path.name,
        "size": size,
        "mime_type": mime_type,
        "kind": "image" if is_image else "document",
    }
    if is_image:
        if size > _MAX_IMAGE_INLINE_BYTES:
            pick["error"] = "image_too_large"
        else:
            pick["base64"] = base64.b64encode(file_path.read_bytes()).decode("ascii")
    return pick


def prepare_attachments(
    items: list[dict[str, Any]] | None = None,
    folder_path: str | None = None,
    root: Path | None = None,
    allow_path_predicate: Any = None,
) -> dict[str, Any]:
    """Convert selected library/artifact files or a folder into chat attachment payloads.

    For folders:
    - <= 5 lightweight files with no nested subdirectories -> direct LocalFilePick list.
    - Otherwise -> structured folder context snippet so Agent reads files on demand
      without exceeding MAX_ATTACHMENT_COUNT or blowing up tokens.
    """
    base = (root or get_library_root()).resolve()

    if folder_path is not None:
        folder_dir, norm_folder = resolve_library_path(folder_path, base)
        if not folder_dir.exists() or not folder_dir.is_dir():
            raise LibraryError(404, "FOLDER_NOT_FOUND", "Folder does not exist.")

        direct_files: list[Path] = []
        has_subdirs = False
        all_rel_files: list[str] = []
        for dirpath, dirnames, filenames in os.walk(folder_dir, followlinks=False):
            current_dir = Path(dirpath)
            dirnames[:] = [
                d
                for d in sorted(dirnames)
                if not d.startswith(".") and not is_link_entry(current_dir / d)
            ]
            if dirnames and current_dir.resolve() == folder_dir.resolve():
                has_subdirs = True
            for fname in sorted(filenames):
                if fname.startswith("."):
                    continue
                fpath = current_dir / fname
                if is_link_entry(fpath):
                    continue
                rel = fpath.relative_to(folder_dir).as_posix()
                all_rel_files.append(rel)
                if current_dir.resolve() == folder_dir.resolve():
                    direct_files.append(fpath)

        folder_name = folder_dir.name if norm_folder else "我的资料"
        if not all_rel_files:
            return {
                "mode": "folder_context",
                "folder_name": folder_name,
                "folder_abs_path": str(folder_dir.resolve()),
                "file_count": 0,
                "picks": [],
                "context_text": f"[资料库目录上下文]\n目录: {folder_name}\n路径: {folder_dir.resolve()}\n（当前目录为空）",
            }

        if not has_subdirs and len(direct_files) <= _MAX_DIRECT_FOLDER_FILES:
            picks = [_build_local_file_pick(fpath) for fpath in direct_files]
            return {
                "mode": "files",
                "folder_name": folder_name,
                "folder_abs_path": str(folder_dir.resolve()),
                "file_count": len(picks),
                "picks": picks,
                "context_text": "",
            }

        listed = all_rel_files[:_MAX_FOLDER_CONTEXT_LISTING]
        listing_lines = "\n".join(f"- {rel}" for rel in listed)
        more_note = (
            f"\n- ...（其余 {len(all_rel_files) - len(listed)} 个文件）"
            if len(all_rel_files) > len(listed)
            else ""
        )
        context_text = (
            f"请结合资料库目录「{folder_name}」中的文件协助我：\n\n"
            f"[资料库目录上下文]\n"
            f"目录路径: {folder_dir.resolve()}\n"
            f"文件总数: {len(all_rel_files)}\n"
            f"文件清单:\n{listing_lines}{more_note}\n"
            f"（请按需读取上述目录中的文件进行分析。）"
        )
        return {
            "mode": "folder_context",
            "folder_name": folder_name,
            "folder_abs_path": str(folder_dir.resolve()),
            "file_count": len(all_rel_files),
            "picks": [],
            "context_text": context_text,
        }

    picks: list[dict[str, Any]] = []
    for entry in items or []:
        if not isinstance(entry, dict):
            continue
        source = str(entry.get("source") or "library")
        path = str(entry.get("path") or "")
        if not path:
            continue
        resolved = resolve_readable_file(
            source,
            path,
            root=base,
            allow_path_predicate=allow_path_predicate,
        )
        picks.append(_build_local_file_pick(resolved))
        key = library_item_key(path) if source == "library" else artifact_item_key(resolved)
        record_recent(
            key=key,
            source=source,
            path=path if source == "library" else str(resolved),
            name=resolved.name,
            session_id=entry.get("session_id"),
            session_title=entry.get("session_title"),
            root=base,
        )

    return {
        "mode": "files",
        "file_count": len(picks),
        "picks": picks,
        "context_text": "",
    }
