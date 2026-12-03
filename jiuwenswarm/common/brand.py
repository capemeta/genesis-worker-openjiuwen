# Copyright (c) Genesis AI. All rights reserved.

"""Centralized downstream brand configuration for prompts and agent personas.

Isolating brand names here keeps upstream sync conflicts minimal while allowing
consistent product naming across system prompts, rails, protocols, and default
digital colleagues. Runtime directories, package names, CLI commands, and
environment variable prefixes remain unchanged for upstream compatibility.
"""

from __future__ import annotations

import os

PRODUCT_NAME_ZH = "启元AI Worker"
PRODUCT_NAME_EN = "Genesis AI Worker"

BRAND_FAMILY_ZH = "启元AI"
BRAND_FAMILY_EN = "Genesis AI"

DEFAULT_COLLEAGUE_NAME_ZH = "小元"


def _is_chinese_language(language: str | None) -> bool:
    """Return True when the normalized language selector refers to Chinese."""
    normalized = (language or "").strip().lower()
    return normalized in {"cn", "zh", "zh-cn", "zh_cn"}


def get_product_name(language: str | None = "cn") -> str:
    """Return the localized product display name with optional env override.

    Args:
        language: Language tag such as ``"cn"``, ``"zh"``, or ``"en"``.

    Returns:
        Localized product name for user-facing prompts.
    """
    if _is_chinese_language(language):
        override = os.environ.get("GENESIS_PRODUCT_NAME_ZH", "").strip()
        return override or PRODUCT_NAME_ZH
    override = os.environ.get("GENESIS_PRODUCT_NAME_EN", "").strip()
    return override or PRODUCT_NAME_EN


def get_brand_family(language: str | None = "cn") -> str:
    """Return the localized brand family name with optional env override.

    Args:
        language: Language tag such as ``"cn"``, ``"zh"``, or ``"en"``.

    Returns:
        Localized brand family name.
    """
    if _is_chinese_language(language):
        override = os.environ.get("GENESIS_BRAND_FAMILY_ZH", "").strip()
        return override or BRAND_FAMILY_ZH
    override = os.environ.get("GENESIS_BRAND_FAMILY_EN", "").strip()
    return override or BRAND_FAMILY_EN


__all__ = [
    "BRAND_FAMILY_EN",
    "BRAND_FAMILY_ZH",
    "DEFAULT_COLLEAGUE_NAME_ZH",
    "PRODUCT_NAME_EN",
    "PRODUCT_NAME_ZH",
    "get_brand_family",
    "get_product_name",
]
