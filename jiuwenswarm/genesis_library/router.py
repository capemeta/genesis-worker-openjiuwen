"""HTTP router for /api/genesis/library/* integrated with app_web.py."""

from __future__ import annotations

import base64
import json
import logging
import os
import re
from pathlib import Path
from typing import Any
from urllib.parse import ParseResult, parse_qs, quote, unquote

from jiuwenswarm.genesis_library.artifact_scanner import scan_all_artifacts
from jiuwenswarm.genesis_library.attach_bridge import prepare_attachments
from jiuwenswarm.genesis_library.colleague_scanner import (
    dispatch_to_colleague,
    list_colleagues,
    scan_colleague_artifacts,
)
from jiuwenswarm.genesis_library.storage import (
    LibraryError,
    archive_artifact,
    create_folder,
    create_text_file,
    get_tree,
    guess_mime_type,
    list_entries,
    move_entries,
    move_to_trash,
    open_in_default_app,
    purge_trash,
    read_text_content,
    record_recent,
    rename_entry,
    resolve_readable_file,
    restore_from_trash,
    reveal_in_explorer,
    save_uploaded_file,
    set_item_category,
    toggle_favorite,
    write_text_content,
)

logger = logging.getLogger(__name__)

GENESIS_LIBRARY_PREFIX = "/api/genesis/library"
_MAX_JSON_BODY_BYTES = 120 * 1024 * 1024
_MAX_UPLOAD_BYTES = 100 * 1024 * 1024
_RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")


def _query_map(parsed: ParseResult) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(parsed.query, keep_blank_values=True).items()}


def _is_same_origin(handler: Any) -> bool:
    """Reject cross-site mutating requests."""
    fetch_site = (handler.headers.get("Sec-Fetch-Site") or "").strip().lower()
    if fetch_site and fetch_site not in {"same-origin", "same-site", "none"}:
        return False
    origin = (handler.headers.get("Origin") or "").strip()
    host = (handler.headers.get("Host") or "").strip().lower()
    if origin and host:
        from urllib.parse import urlparse

        parsed_origin = urlparse(origin)
        origin_host = (parsed_origin.netloc or "").strip().lower()
        if origin_host and origin_host != host:
            # Allow Vite dev server proxy on localhost/127.0.0.1.
            local_hosts = {"localhost", "127.0.0.1", "[::1]"}
            origin_hostname = (parsed_origin.hostname or "").lower()
            req_hostname = host.split(":", 1)[0].lower()
            if not (origin_hostname in local_hosts and req_hostname in local_hosts):
                return False
    return True


def _read_json_body(handler: Any) -> dict[str, Any]:
    length = int(handler.headers.get("Content-Length") or "0")
    if length < 0 or length > _MAX_JSON_BODY_BYTES:
        raise LibraryError(413, "BODY_TOO_LARGE", "Request payload is too large.")
    if length == 0:
        return {}
    raw = handler.rfile.read(length)
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise LibraryError(400, "INVALID_JSON", "Invalid JSON payload.") from exc
    if not isinstance(data, dict):
        raise LibraryError(400, "INVALID_JSON", "JSON payload must be an object.")
    return data


def _serve_raw_file(handler: Any, file_path: Path, download: bool) -> None:
    size = file_path.stat().st_size
    mime_type = guess_mime_type(file_path.name)
    range_header = (handler.headers.get("Range") or "").strip()
    start = 0
    end = size - 1
    status = 200

    if range_header and size > 0:
        match = _RANGE_RE.match(range_header)
        if match:
            start_str, end_str = match.group(1), match.group(2)
            if start_str and end_str:
                start, end = int(start_str), min(int(end_str), size - 1)
            elif start_str:
                start, end = int(start_str), size - 1
            elif end_str:
                suffix_len = int(end_str)
                start, end = max(0, size - suffix_len), size - 1
            if start > end or start >= size:
                handler.send_response(416)
                handler.send_header("Content-Range", f"bytes */{size}")
                handler.send_header("Content-Length", "0")
                handler.end_headers()
                return
            status = 206

    content_len = 0 if size == 0 else (end - start + 1)
    handler.send_response(status)
    handler.send_header("Content-Type", mime_type)
    handler.send_header("Content-Length", str(content_len))
    handler.send_header("Accept-Ranges", "bytes")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    if mime_type in {"text/html", "image/svg+xml"} and not hasattr(handler, "_host_document_policy"):
        handler.send_header(
            "Content-Security-Policy",
            "sandbox allow-scripts allow-forms allow-popups allow-modals allow-downloads",
        )
    if download:
        encoded = quote(file_path.name)
        handler.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{encoded}")
    if status == 206:
        handler.send_header("Content-Range", f"bytes {start}-{end}/{size}")
    handler.end_headers()

    if handler.command == "HEAD" or content_len == 0:
        return
    with file_path.open("rb") as fh:
        if start > 0:
            fh.seek(start)
        remaining = content_len
        while remaining > 0:
            chunk = fh.read(min(65536, remaining))
            if not chunk:
                break
            handler.wfile.write(chunk)
            remaining -= len(chunk)


def _handle_upload(handler: Any, query: dict[str, str]) -> dict[str, Any]:
    content_type = (handler.headers.get("Content-Type") or "").lower()
    if "application/json" in content_type:
        body = _read_json_body(handler)
        parent_path = str(body.get("parent_path") or "")
        filename = str(body.get("filename") or "")
        category = str(body.get("category") or "")
        b64 = str(body.get("content_base64") or "")
        if not filename:
            raise LibraryError(400, "MISSING_FILENAME", "Filename is required.")
        try:
            raw_bytes = base64.b64decode(b64, validate=False)
        except Exception as exc:  # noqa: BLE001
            raise LibraryError(400, "INVALID_BASE64", "Invalid base64 upload content.") from exc
        if len(raw_bytes) > _MAX_UPLOAD_BYTES:
            raise LibraryError(413, "FILE_TOO_LARGE", "Uploaded file exceeds 100 MB limit.")
        item = save_uploaded_file(parent_path, filename, raw_bytes, category=category or None)
        return {"item": item}

    # Raw binary upload with X-File-Name header + query parent_path & optional category.
    length = int(handler.headers.get("Content-Length") or "0")
    if length < 0 or length > _MAX_UPLOAD_BYTES:
        raise LibraryError(413, "FILE_TOO_LARGE", "Uploaded file exceeds 100 MB limit.")
    raw_name = handler.headers.get("X-File-Name") or query.get("filename") or ""
    filename = unquote(raw_name).strip()
    if not filename:
        raise LibraryError(400, "MISSING_FILENAME", "Filename header is required.")
    parent_path = query.get("parent_path", "")
    category = query.get("category", "")
    raw_bytes = handler.rfile.read(length) if length > 0 else b""
    item = save_uploaded_file(parent_path, filename, raw_bytes, category=category or None)
    return {"item": item}


def dispatch_genesis_library_request(handler: Any, parsed: ParseResult) -> bool:
    """Handle /api/genesis/library/* routes; return True if handled."""
    path = parsed.path
    if path != GENESIS_LIBRARY_PREFIX and not path.startswith(f"{GENESIS_LIBRARY_PREFIX}/"):
        return False

    subpath = path[len(GENESIS_LIBRARY_PREFIX) :] or "/"
    method = str(handler.command or "GET").upper()
    query = _query_map(parsed)

    if method in {"POST", "PATCH", "PUT", "DELETE"} and not _is_same_origin(handler):
        handler._write_json(403, {"code": "CROSS_SITE_REJECTED", "error": "Cross-site request rejected."})
        return True

    try:
        if method == "GET":
            if subpath == "/tree":
                handler._write_json(200, get_tree())
                return True
            if subpath == "/list":
                allow_pred = getattr(handler, "_is_path_under_allowed_root", None)
                handler._write_json(
                    200,
                    list_entries(
                        rel_path=query.get("path", ""),
                        view=query.get("view", "folder"),
                        q=query.get("q", ""),
                        category=query.get("category", "all"),
                        origin=query.get("origin", "all"),
                        allow_path_predicate=allow_pred,
                    ),
                )
                return True
            if subpath == "/artifacts":
                fav_only = query.get("favorites_only", "").lower() in {"1", "true", "yes"}
                include_intermediate = query.get("include_intermediate", "").lower() in {
                    "1",
                    "true",
                    "yes",
                }
                handler._write_json(
                    200,
                    scan_all_artifacts(
                        q=query.get("q", ""),
                        category=query.get("category", "all"),
                        favorites_only=fav_only,
                        include_intermediate=include_intermediate,
                    ),
                )
                return True
            if subpath == "/colleagues":
                handler._write_json(200, list_colleagues())
                return True
            if subpath == "/colleague-artifacts":
                fav_only = query.get("favorites_only", "").lower() in {"1", "true", "yes"}
                handler._write_json(
                    200,
                    scan_colleague_artifacts(
                        colleague_id=query.get("colleague_id", ""),
                        channel=query.get("channel", "all"),
                        flow=query.get("flow", "output"),
                        category=query.get("category", "all"),
                        q=query.get("q", ""),
                        favorites_only=fav_only,
                    ),
                )
                return True
            if subpath == "/content":
                allow_pred = getattr(handler, "_is_path_under_allowed_root", None)
                handler._write_json(
                    200,
                    read_text_content(
                        source=query.get("source", "library"),
                        path=query.get("path", ""),
                        allow_path_predicate=allow_pred,
                    ),
                )
                return True
            if subpath == "/raw":
                allow_pred = getattr(handler, "_is_path_under_allowed_root", None)
                file_path = resolve_readable_file(
                    source=query.get("source", "library"),
                    path=query.get("path", ""),
                    allow_path_predicate=allow_pred,
                )
                download = query.get("download", "").lower() in {"1", "true", "yes"}
                _serve_raw_file(handler, file_path, download=download)
                return True
            handler._write_json(404, {"code": "NOT_FOUND", "error": f"Unknown route: {subpath}"})
            return True

        if method == "POST":
            if subpath == "/folders":
                body = _read_json_body(handler)
                item = create_folder(str(body.get("parent_path") or ""), str(body.get("name") or ""))
                handler._write_json(201, {"item": item})
                return True
            if subpath == "/files/create":
                body = _read_json_body(handler)
                item = create_text_file(
                    str(body.get("parent_path") or ""),
                    str(body.get("name") or ""),
                    str(body.get("content") or ""),
                )
                handler._write_json(201, {"item": item})
                return True
            if subpath == "/upload":
                result = _handle_upload(handler, query)
                handler._write_json(201, result)
                return True
            if subpath == "/move":
                body = _read_json_body(handler)
                paths = [str(p) for p in (body.get("paths") or []) if isinstance(p, str)]
                moved = move_entries(paths, str(body.get("target_dir") or ""))
                handler._write_json(200, {"items": moved})
                return True
            if subpath == "/trash":
                body = _read_json_body(handler)
                paths = [str(p) for p in (body.get("paths") or []) if isinstance(p, str)]
                records = move_to_trash(paths)
                handler._write_json(200, {"trashed": records})
                return True
            if subpath == "/trash/restore":
                body = _read_json_body(handler)
                ids = [str(i) for i in (body.get("trash_ids") or []) if isinstance(i, str)]
                restored = restore_from_trash(ids)
                handler._write_json(200, {"items": restored})
                return True
            if subpath == "/favorite":
                body = _read_json_body(handler)
                res = toggle_favorite(
                    key=str(body.get("key") or ""),
                    favorite=bool(body.get("favorite")),
                    source=str(body.get("source") or "library"),
                    path=str(body.get("path") or ""),
                    name=str(body.get("name") or ""),
                    session_id=body.get("session_id"),
                    session_title=body.get("session_title"),
                )
                handler._write_json(200, res)
                return True
            if subpath == "/recent":
                body = _read_json_body(handler)
                record_recent(
                    key=str(body.get("key") or ""),
                    source=str(body.get("source") or "library"),
                    path=str(body.get("path") or ""),
                    name=str(body.get("name") or ""),
                    session_id=body.get("session_id"),
                    session_title=body.get("session_title"),
                )
                handler._write_json(200, {"ok": True})
                return True
            if subpath == "/archive-artifact":
                body = _read_json_body(handler)
                item = archive_artifact(
                    source_path=str(body.get("source_path") or ""),
                    target_dir=str(body.get("target_dir") or ""),
                    session_id=str(body.get("session_id") or ""),
                    session_title=str(body.get("session_title") or ""),
                )
                handler._write_json(201, {"item": item})
                return True
            if subpath == "/content":
                body = _read_json_body(handler)
                item = write_text_content(str(body.get("path") or ""), str(body.get("content") or ""))
                handler._write_json(200, {"item": item})
                return True
            if subpath == "/prepare-attach":
                body = _read_json_body(handler)
                allow_pred = getattr(handler, "_is_path_under_allowed_root", None)
                res = prepare_attachments(
                    items=body.get("items") if isinstance(body.get("items"), list) else None,
                    folder_path=body.get("folder_path") if isinstance(body.get("folder_path"), str) else None,
                    allow_path_predicate=allow_pred,
                )
                handler._write_json(200, res)
                return True
            if subpath == "/dispatch-colleague":
                body = _read_json_body(handler)
                res = dispatch_to_colleague(
                    colleague_id=str(body.get("colleague_id") or ""),
                    items=body.get("items") if isinstance(body.get("items"), list) else None,
                    folder_path=body.get("folder_path") if isinstance(body.get("folder_path"), str) else None,
                    instruction=str(body.get("instruction") or ""),
                )
                handler._write_json(200, res)
                return True
            if subpath == "/reveal":
                body = _read_json_body(handler)
                allow_pred = getattr(handler, "_is_path_under_allowed_root", None)
                res = reveal_in_explorer(
                    source=str(body.get("source") or "library"),
                    path=str(body.get("path") or ""),
                    allow_path_predicate=allow_pred,
                )
                handler._write_json(200, res)
                return True
            if subpath == "/open":
                body = _read_json_body(handler)
                allow_pred = getattr(handler, "_is_path_under_allowed_root", None)
                res = open_in_default_app(
                    source=str(body.get("source") or "library"),
                    path=str(body.get("path") or ""),
                    allow_path_predicate=allow_pred,
                )
                handler._write_json(200, res)
                return True
            handler._write_json(404, {"code": "NOT_FOUND", "error": f"Unknown route: {subpath}"})
            return True

        if method == "PATCH":
            if subpath == "/rename":
                body = _read_json_body(handler)
                item = rename_entry(str(body.get("path") or ""), str(body.get("new_name") or ""))
                handler._write_json(200, {"item": item})
                return True
            if subpath == "/category":
                body = _read_json_body(handler)
                raw_cat = body.get("category")
                res = set_item_category(
                    key=str(body.get("key") or ""),
                    category=None if raw_cat is None else str(raw_cat),
                )
                handler._write_json(200, res)
                return True
            handler._write_json(404, {"code": "NOT_FOUND", "error": f"Unknown route: {subpath}"})
            return True

        if method == "DELETE":
            if subpath == "/trash":
                res = purge_trash(trash_id=query.get("id") or None)
                handler._write_json(200, res)
                return True
            handler._write_json(404, {"code": "NOT_FOUND", "error": f"Unknown route: {subpath}"})
            return True

        handler._write_json(405, {"code": "METHOD_NOT_ALLOWED", "error": "Method not allowed."})
        return True
    except LibraryError as exc:
        handler._write_json(exc.status_code, {"code": exc.code, "error": exc.message})
        return True
    except Exception as exc:  # noqa: BLE001
        logger.exception("[genesis_library] Unhandled error on %s %s", method, subpath)
        handler._write_json(500, {"code": "INTERNAL_ERROR", "error": str(exc)})
        return True
