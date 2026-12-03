"""Data models and structured errors for Genesis Platform skills."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


class GenesisSkillError(Exception):
    """Structured error returned by Genesis skills services and HTTP router."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        hint: str = "",
        http_status: int = 400,
        detail: dict[str, Any] | None = None,
        recoverable: bool = True,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint
        self.http_status = http_status
        self.detail = detail or {}
        self.recoverable = recoverable

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "code": self.code,
            "message": self.message,
            "hint": self.hint,
            "recoverable": self.recoverable,
        }
        if self.detail:
            payload["detail"] = self.detail
        return payload


@dataclass
class GenesisSkillProvenance:
    """Trusted local provenance persisted under <skill_dir>/.archive/genesis-provenance.json."""

    schema_version: int = 1
    source: str = "genesis-platform"
    issuer: str = ""
    platform_base_url: str = ""
    user_sub: str = ""
    org_id: str = ""
    org_name: str = ""
    resource_id: str = ""
    catalog_key: str = ""
    display_name: str = ""
    version_id: str = ""
    version_number: int = 0
    version_label: str = ""
    digest_algorithm: str = "sha256"
    artifact_sha256: str = ""
    content_sha256: str = ""
    checksum_algo_version: int = 2
    content_kind: str = "prompt_template"
    installed_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: Any) -> GenesisSkillProvenance | None:
        if not isinstance(raw, dict):
            return None
        if str(raw.get("source") or "").strip() != "genesis-platform":
            return None
        resource_id = str(raw.get("resource_id") or "").strip()
        version_id = str(raw.get("version_id") or "").strip()
        catalog_key = str(raw.get("catalog_key") or "").strip()
        artifact_sha256 = str(raw.get("artifact_sha256") or "").strip().lower()
        if not resource_id or not version_id or not catalog_key or len(artifact_sha256) != 64:
            return None
        return cls(
            schema_version=int(raw.get("schema_version") or 1),
            source="genesis-platform",
            issuer=str(raw.get("issuer") or "").strip().rstrip("/"),
            platform_base_url=str(raw.get("platform_base_url") or "").strip().rstrip("/"),
            user_sub=str(raw.get("user_sub") or "").strip(),
            org_id=str(raw.get("org_id") or "").strip(),
            org_name=str(raw.get("org_name") or "").strip(),
            resource_id=resource_id,
            catalog_key=catalog_key,
            display_name=str(raw.get("display_name") or catalog_key).strip(),
            version_id=version_id,
            version_number=int(raw.get("version_number") or 0),
            version_label=str(raw.get("version_label") or "").strip(),
            digest_algorithm=str(raw.get("digest_algorithm") or "sha256").strip().lower(),
            artifact_sha256=artifact_sha256,
            content_sha256=str(raw.get("content_sha256") or "").strip().lower(),
            checksum_algo_version=int(raw.get("checksum_algo_version") or 2),
            content_kind=str(raw.get("content_kind") or "prompt_template").strip(),
            installed_at=str(raw.get("installed_at") or "").strip(),
        )


@dataclass
class GenesisSkillManifest:
    """Normalized S-2 manifest returned by Platform."""

    org_id: str
    org_name: str
    resource_id: str
    catalog_key: str
    name: str
    version_id: str
    version_number: int
    version_label: str
    checksum_sha256: str
    size_bytes: int
    content_kind: str
    supported_os: list[str] = field(default_factory=lambda: ["windows", "macos", "linux"])
    bundle_path: str = ""
    issued_at: str = ""

    @classmethod
    def from_dict(cls, raw: Any) -> GenesisSkillManifest | None:
        if not isinstance(raw, dict):
            return None
        org_id = str(raw.get("org_id") or "").strip()
        resource_id = str(raw.get("resource_id") or "").strip()
        catalog_key = str(raw.get("catalog_key") or "").strip()
        version_id = str(raw.get("version_id") or "").strip()
        checksum = str(raw.get("checksum_sha256") or "").strip().lower()
        size_bytes = raw.get("size_bytes")
        if (
            not org_id
            or not resource_id
            or not catalog_key
            or not version_id
            or len(checksum) != 64
            or not isinstance(size_bytes, int)
            or size_bytes <= 0
        ):
            return None
        req = raw.get("runtime_requirements") if isinstance(raw.get("runtime_requirements"), dict) else {}
        content_kind = str(req.get("content_kind") or "prompt_template").strip()
        raw_os = req.get("supported_os")
        supported_os = (
            [str(item).strip().lower() for item in raw_os if isinstance(item, str) and item.strip()]
            if isinstance(raw_os, list)
            else ["windows", "macos", "linux"]
        )
        return cls(
            org_id=org_id,
            org_name=str(raw.get("org_name") or "").strip(),
            resource_id=resource_id,
            catalog_key=catalog_key,
            name=str(raw.get("name") or catalog_key).strip(),
            version_id=version_id,
            version_number=int(raw.get("version_number") or 0),
            version_label=str(raw.get("version_label") or "").strip(),
            checksum_sha256=checksum,
            size_bytes=size_bytes,
            content_kind=content_kind,
            supported_os=supported_os or ["windows", "macos", "linux"],
            bundle_path=str(raw.get("bundle_path") or "").strip(),
            issued_at=str(raw.get("issued_at") or "").strip(),
        )
