"""LLM 接入层：OpenAI 兼容 ChatModel + 稳健的结构化输出。

- 正式模式：langchain_openai.ChatOpenAI，指向任意 OpenAI 兼容 base_url。
- 结构化输出：优先 with_structured_output（function_calling / json_schema / json_mode），
  如果模型/网关不支持该方式，自动降级为「提示词约束 + Pydantic 解析 + 一次纠错重试」。
- 代码生成不走 JSON（大段 C# 塞进 JSON 容易转义出错），改用文件块协议，见 workspace.parse_file_blocks。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Literal, TypeVar

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, ValidationError

from .config import ConfigError, Settings

T = TypeVar("T", bound=BaseModel)
Role = Literal["default", "code", "review"]


class LLMOutputError(RuntimeError):
    """模型输出无法解析为期望结构。"""


def build_chat_model(settings: Settings, role: Role = "default") -> BaseChatModel:
    if settings.offline:
        from .fake import OfflineGameModel

        return OfflineGameModel()

    if not settings.api_key:
        raise ConfigError(
            "未配置 API Key：请在 .env 中设置 SDD_API_KEY（或 OPENAI_API_KEY），"
            "并按需设置 SDD_BASE_URL / SDD_MODEL；也可以加 --offline 用内置离线模型跑通流程。"
        )
    from langchain_openai import ChatOpenAI

    model = {
        "code": settings.model_code,
        "review": settings.model_review,
    }.get(role) or settings.model
    kwargs: dict = dict(
        model=model,
        api_key=settings.api_key,
        temperature=settings.temperature,
        timeout=settings.timeout,
        max_retries=3,
    )
    if settings.base_url:
        kwargs["base_url"] = settings.base_url
    if settings.max_tokens:
        kwargs["max_tokens"] = settings.max_tokens
    return ChatOpenAI(**kwargs)


def message_text(msg: BaseMessage) -> str:
    content = msg.content
    if isinstance(content, str):
        return content
    parts: list[str] = []
    for block in content:
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block, dict) and block.get("type") == "text":
            parts.append(str(block.get("text", "")))
    return "".join(parts)


_FENCE_RE = re.compile(r"^\s*```[a-zA-Z0-9_-]*\s*\n(.*?)\n```\s*$", re.S)


def strip_outer_fence(text: str) -> str:
    """模型常把整篇 Markdown 包进 ```markdown 代码块，这里剥掉最外层。"""
    m = _FENCE_RE.match(text)
    return m.group(1) if m else text.strip()


def extract_json(text: str) -> str:
    fenced = re.search(r"```(?:json)?\s*\n(.*?)\n```", text, re.S)
    if fenced:
        return fenced.group(1).strip()
    start = min([i for i in (text.find("{"), text.find("[")) if i != -1], default=-1)
    if start == -1:
        raise LLMOutputError("输出中没有 JSON")
    end = max(text.rfind("}"), text.rfind("]"))
    return text[start : end + 1]


@dataclass
class LLMClient:
    """按角色缓存 ChatModel，并提供文本 / 结构化两种调用。"""

    settings: Settings
    _models: dict[str, BaseChatModel] = field(default_factory=dict)

    def model(self, role: Role = "default") -> BaseChatModel:
        if role not in self._models:
            self._models[role] = build_chat_model(self.settings, role)
        return self._models[role]

    # ---------- 文本 ----------
    def text(self, system: str, user: str, role: Role = "default") -> str:
        msg = self.model(role).invoke([SystemMessage(system), HumanMessage(user)])
        return message_text(msg)

    # ---------- 结构化 ----------
    def structured(self, schema: type[T], system: str, user: str, role: Role = "default") -> T:
        method = self.settings.structured_method
        if method != "prompt":
            try:
                runnable = self.model(role).with_structured_output(schema, method=method)
                result = runnable.invoke([SystemMessage(system), HumanMessage(user)])
                if isinstance(result, schema):
                    return result
                if isinstance(result, dict):
                    return schema.model_validate(result)
            except ConfigError:
                raise
            except Exception:  # noqa: BLE001 —— 网关不支持 tools/json_schema 时降级
                pass
        return self._structured_by_prompt(schema, system, user, role)

    def _structured_by_prompt(self, schema: type[T], system: str, user: str, role: Role) -> T:
        schema_json = json.dumps(schema.model_json_schema(), ensure_ascii=False)
        instruction = (
            "\n\n## 输出格式（必须遵守）\n只输出一个符合下列 JSON Schema 的 JSON 对象，"
            "不要输出任何解释文字。\n" + schema_json
        )
        messages: list[BaseMessage] = [SystemMessage(system + instruction), HumanMessage(user)]
        last_error = ""
        for _ in range(2):
            reply = self.model(role).invoke(messages)
            raw = message_text(reply)
            try:
                return schema.model_validate_json(extract_json(raw))
            except (ValidationError, LLMOutputError, ValueError) as exc:
                last_error = str(exc)[:1500]
                messages += [
                    AIMessage(raw),
                    HumanMessage(f"上面的输出无法通过校验：\n{last_error}\n请只输出修正后的 JSON。"),
                ]
        raise LLMOutputError(f"{schema.__name__} 结构化输出解析失败：{last_error}")
