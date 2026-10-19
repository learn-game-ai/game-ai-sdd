"""运行配置：从环境变量 / .env 读取，支持任何 OpenAI 兼容接口（火山方舟/豆包、OpenAI、DeepSeek、内部网关）。"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv


class ConfigError(RuntimeError):
    """配置缺失或非法。"""


def _env(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name)
    return value if value not in (None, "") else default


def _env_int(name: str, default: int) -> int:
    raw = _env(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError as exc:  # 显式报错，不静默吞掉
        raise ConfigError(f"环境变量 {name}={raw!r} 不是整数") from exc


def _env_float(name: str, default: float) -> float:
    raw = _env(name)
    if raw is None:
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ConfigError(f"环境变量 {name}={raw!r} 不是数字") from exc


STRUCTURED_METHODS = ("function_calling", "json_schema", "json_mode", "prompt")


@dataclass
class Settings:
    # ---- LLM ----
    api_key: str | None = None
    base_url: str | None = None
    model: str = "gpt-4o-mini"
    model_code: str | None = None  # 编码阶段（implement/fix）可单独指定更强的代码模型
    model_review: str | None = None  # 自动评审阶段可单独指定模型
    temperature: float = 0.2
    max_tokens: int | None = None
    timeout: float = 180.0
    structured_method: str = "function_calling"
    # ---- 流程 ----
    max_revisions: int = 2  # auto 模式下每个阶段最多被评审打回的次数
    max_fix_attempts: int = 3  # 编译失败后自动修复的最大轮数
    compile_scope: str = "generated"  # generated=只编译本流程生成的脚本；assets=编译 Assets 下全部 .cs
    # ---- Unity / C# 校验 ----
    unity_managed_dir: str | None = None
    extra_refs: list[str] = field(default_factory=list)
    nunit_dll: str | None = None
    csharp_langversion: str = "9.0"
    # ---- 离线演示 ----
    offline: bool = False

    @classmethod
    def load(cls, workspace: Path | None = None, offline: bool = False) -> "Settings":
        if workspace is not None:
            load_dotenv(workspace / ".env", override=False)
        load_dotenv(Path.cwd() / ".env", override=False)

        method = _env("SDD_STRUCTURED_METHOD", "function_calling")
        if method not in STRUCTURED_METHODS:
            raise ConfigError(f"SDD_STRUCTURED_METHOD 只能是 {STRUCTURED_METHODS}，当前为 {method!r}")
        scope = _env("SDD_COMPILE_SCOPE", "generated")
        if scope not in ("generated", "assets"):
            raise ConfigError(f"SDD_COMPILE_SCOPE 只能是 generated 或 assets，当前为 {scope!r}")
        max_tokens_raw = _env("SDD_MAX_TOKENS")

        settings = cls(
            api_key=_env("SDD_API_KEY") or _env("OPENAI_API_KEY"),
            base_url=_env("SDD_BASE_URL") or _env("OPENAI_BASE_URL"),
            model=_env("SDD_MODEL", "gpt-4o-mini"),
            model_code=_env("SDD_MODEL_CODE"),
            model_review=_env("SDD_MODEL_REVIEW"),
            temperature=_env_float("SDD_TEMPERATURE", 0.2),
            max_tokens=int(max_tokens_raw) if max_tokens_raw else None,
            timeout=_env_float("SDD_TIMEOUT", 180.0),
            structured_method=method,
            max_revisions=_env_int("SDD_MAX_REVISIONS", 2),
            max_fix_attempts=_env_int("SDD_MAX_FIX_ATTEMPTS", 3),
            compile_scope=scope,
            unity_managed_dir=_env("UNITY_MANAGED_DIR"),
            extra_refs=[p for p in (_env("SDD_EXTRA_REFS", "") or "").split(os.pathsep) if p],
            nunit_dll=_env("SDD_NUNIT_DLL"),
            csharp_langversion=_env("SDD_CSHARP_LANGVERSION", "9.0"),
            offline=offline,
        )
        if offline:
            # 离线桩模型只会输出文本，结构化输出走 prompt 解析通道
            settings.structured_method = "prompt"
        return settings
