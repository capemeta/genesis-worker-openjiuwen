"""Structured error definitions for Genesis AI authentication."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from jiuwenswarm.common.brand import PRODUCT_NAME_ZH


@dataclass
class GenesisAuthError(Exception):
    """Structured authentication error safe to surface to the UI.

    Attributes:
        code: Stable machine-readable error code for frontend mapping.
        message: Human-readable primary message.
        hint: Actionable troubleshooting hint for the user.
        detail: Optional sanitized diagnostic detail (never contains tokens).
        http_status: HTTP status code to return from API endpoints.
        recoverable: Whether retrying or updating server settings can resolve it.
    """

    code: str
    message: str
    hint: str = ""
    detail: str = ""
    http_status: int = 400
    recoverable: bool = True

    def __str__(self) -> str:
        return f"[{self.code}] {self.message}"

    def to_dict(self) -> dict[str, Any]:
        """Serialize into a JSON-friendly dictionary."""
        return {
            "code": self.code,
            "message": self.message,
            "hint": self.hint,
            "detail": self.detail,
            "recoverable": self.recoverable,
        }


def make_auth_unreachable_error(issuer: str, detail: str = "") -> GenesisAuthError:
    """Create a friendly error when the Genesis Auth server cannot be reached."""
    return GenesisAuthError(
        code="AUTH_UNREACHABLE",
        message="无法连接到启元认证服务",
        hint=f"请确认认证服务（{issuer}）已启动、网络可达，或在下方“服务配置”中检查地址是否正确。",
        detail=detail,
        http_status=503,
        recoverable=True,
    )


def make_auth_timeout_error(issuer: str, detail: str = "") -> GenesisAuthError:
    """Create a friendly error when connecting to Genesis Auth times out."""
    return GenesisAuthError(
        code="AUTH_TIMEOUT",
        message="连接启元认证服务超时",
        hint=f"认证服务（{issuer}）响应过慢或网络受阻，请检查网络代理设置后重试。",
        detail=detail,
        http_status=504,
        recoverable=True,
    )


def make_auth_server_error(status_code: int, detail: str = "") -> GenesisAuthError:
    """Create a friendly error when Genesis Auth returns a 5xx response."""
    return GenesisAuthError(
        code="AUTH_SERVER_ERROR",
        message="启元认证服务暂时不可用",
        hint=f"认证中心返回异常状态（HTTP {status_code}），请稍后重试或联系管理员。",
        detail=detail,
        http_status=502,
        recoverable=True,
    )


def make_discovery_error(issuer: str, detail: str = "") -> GenesisAuthError:
    """Create a friendly error when OIDC discovery metadata is invalid."""
    return GenesisAuthError(
        code="DISCOVERY_FAILED",
        message="未能识别有效的启元 OIDC 认证服务",
        hint=f"无法从 {issuer}/.well-known/openid-configuration 读取有效配置，请检查服务地址是否包含完整上下文路径（如 /genesis-auth）。",
        detail=detail,
        http_status=502,
        recoverable=True,
    )


def make_invalid_client_or_redirect_error(
    client_id: str,
    redirect_uri: str,
    oauth_error: str = "",
    detail: str = "",
) -> GenesisAuthError:
    """Create an actionable error for client_id / redirect_uri / scope mismatch."""
    return GenesisAuthError(
        code="INVALID_CLIENT_OR_REDIRECT",
        message="客户端配置或回调地址未在认证中心登记",
        hint=(
            f"请确认认证中心已为客户端 {client_id} 配置精确匹配的回调地址：{redirect_uri}"
            + (f"（错误码：{oauth_error}）" if oauth_error else "")
        ),
        detail=detail,
        http_status=400,
        recoverable=True,
    )


def make_user_cancelled_error(detail: str = "") -> GenesisAuthError:
    """Create a friendly error when the user cancels browser authorization."""
    return GenesisAuthError(
        code="USER_CANCELLED",
        message="已取消登录授权",
        hint="您随时可以重新点击登录按钮以连接启元 AI。",
        detail=detail,
        http_status=400,
        recoverable=True,
    )


def make_state_expired_error(detail: str = "") -> GenesisAuthError:
    """Create a friendly error when an OIDC login transaction is expired or invalid."""
    return GenesisAuthError(
        code="STATE_MISMATCH_OR_EXPIRED",
        message="本次登录请求已失效或已过期",
        hint=f"请关闭授权页并返回{PRODUCT_NAME_ZH}重新发起登录。",
        detail=detail,
        http_status=400,
        recoverable=True,
    )


def make_token_exchange_error(detail: str = "") -> GenesisAuthError:
    """Create a friendly error when exchanging the authorization code fails."""
    return GenesisAuthError(
        code="TOKEN_EXCHANGE_FAILED",
        message="换取登录凭证失败",
        hint="认证中心拒绝了本次授权码兑换，请重新发起登录；若持续出现请核对客户端 PKCE 与回调配置。",
        detail=detail,
        http_status=502,
        recoverable=True,
    )


def make_id_token_error(detail: str = "") -> GenesisAuthError:
    """Create a friendly error when ID token signature or claims verification fails."""
    return GenesisAuthError(
        code="ID_TOKEN_INVALID",
        message="身份令牌校验失败",
        hint="认证中心返回的身份信息未通过安全校验（签名、受众或防重放标识不匹配），请重新登录。",
        detail=detail,
        http_status=401,
        recoverable=True,
    )


def make_refresh_failed_error(detail: str = "") -> GenesisAuthError:
    """Create a friendly error when session refresh fails or token was revoked."""
    return GenesisAuthError(
        code="SESSION_EXPIRED",
        message="启元 AI 登录状态已失效",
        hint="您的登录会话已过期或已在其他设备退出，请重新登录以恢复企业能力。",
        detail=detail,
        http_status=401,
        recoverable=True,
    )
