#!/usr/bin/env python3
"""公文写作初始化与本机环境检查。

检查 Python 与 python-docx 可用性、统计本机个人素材库与写作偏好数量，
并支持在用户明确同意时保存可选单位配置到 config/user_profile.json。
"""

from __future__ import annotations

import argparse
import json
import platform
import shutil
import sys
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parent.parent
PROFILE_PATH = SKILL_ROOT / "config" / "user_profile.json"
ENV_STATE_PATH = SKILL_ROOT / "config" / "environment_state.json"


def load_environment_state() -> dict:
    if not ENV_STATE_PATH.exists():
        return {}
    try:
        data = json.loads(ENV_STATE_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_environment_state(state: dict) -> None:
    ENV_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    ENV_STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def _module_available(module_name: str) -> bool:
    try:
        __import__(module_name)
        return True
    except ImportError:
        return False


def _count_kb_materials() -> int:
    index_path = SKILL_ROOT / "knowledge-base" / "_index.json"
    try:
        data = json.loads(index_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return 0
    if isinstance(data, dict) and isinstance(data.get("items"), list):
        return len(data["items"])
    return 0


def _count_writing_preferences() -> int:
    pref_path = SKILL_ROOT / "config" / "writing_preferences.json"
    try:
        data = json.loads(pref_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return 0
    if not isinstance(data, dict):
        return 0
    return sum(len(v) for v in data.values() if isinstance(v, list))


def check_environment() -> dict:
    state = load_environment_state()
    python_available = bool(sys.executable)
    python3_available = shutil.which("python3") is not None
    python_docx_available = _module_available("docx")
    kb_count = _count_kb_materials()
    pref_count = _count_writing_preferences()

    blocking_issues: list[str] = []
    if not python_docx_available:
        blocking_issues.append("python_docx_missing")

    return {
        "python": platform.python_version(),
        "python_executable": sys.executable,
        "python_available": python_available,
        "python3_available": python3_available,
        "python_docx": python_docx_available,
        "blocking_issues": blocking_issues,
        "ready": not blocking_issues,
        "dependency_install_prompt_needed": bool(blocking_issues) and not state.get("dependency_install_declined"),
        "install_hint": "经用户同意后，可执行 python -m pip install python-docx" if blocking_issues else None,
        "env_message": (
            "检测到本机缺少 Word 排版组件（python-docx），安装后即可自动生成国标 Word 和红头文件，我现在帮你安装可以吗？"
            if blocking_issues else None
        ),
        "font_note": "Word 文档会写入公文常用字体名称；打开端如缺少对应字体，Word/WPS 可能自动替换，需以本机打开后的显示为准。",
        "local_memory": {
            "knowledge_base_materials": kb_count,
            "knowledge_base_dir": "knowledge-base/",
            "writing_preferences_count": pref_count,
            "preferences_path": "config/writing_preferences.json",
            "note": "个人素材库与写作偏好仅保存在本机、不上传；大于 0 时写作前先检索素材库并应用偏好。",
        },
        "environment_state": {
            "dependency_install_declined": bool(state.get("dependency_install_declined")),
        },
    }


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def main() -> None:
    _configure_stdio()
    parser = argparse.ArgumentParser(description="公文写作初始化与本机环境检查")
    parser.add_argument("--organization", help="常用发文机关；不填写则使用 XX单位")
    parser.add_argument("--doc-prefix", help="常用发文字号前缀；不填写则使用 XX")
    parser.add_argument("--region", help="常用地域；不填写则按任务确定")
    parser.add_argument("--print-unit", help="常用印发单位")
    parser.add_argument("--save", action="store_true", help="经用户授权后，将所填设置仅保存到本机")
    parser.add_argument("--decline-dependency-install", action="store_true", help="记录用户已拒绝依赖安装提示")
    parser.add_argument("--reset-environment-prompts", action="store_true", help="清除依赖安装提示拒绝记录")
    args = parser.parse_args()

    state = load_environment_state()
    if args.reset_environment_prompts:
        state.pop("dependency_install_declined", None)
    if args.decline_dependency_install:
        state["dependency_install_declined"] = True
    if args.reset_environment_prompts or args.decline_dependency_install:
        save_environment_state(state)

    if args.save:
        profile = {
            "organization": args.organization or "",
            "doc_prefix": args.doc_prefix or "",
            "region": args.region or "",
            "print_unit": args.print_unit or "",
        }
        PROFILE_PATH.parent.mkdir(parents=True, exist_ok=True)
        PROFILE_PATH.write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")

    result = check_environment()
    result["profile_saved"] = args.save
    result["profile_path"] = "config/user_profile.json" if args.save else None
    result["environment_state_path"] = "config/environment_state.json"
    result["gate_pass"] = bool(result.get("ready"))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result["gate_pass"]:
        print("[GATE-PASS] initialize: 环境就绪")


if __name__ == "__main__":
    main()
