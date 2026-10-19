"""Load and render packaged prompts and templates."""

from __future__ import annotations

from importlib import resources


def package_text(directory: str, name: str) -> str:
    return resources.files("game_ai_sdd").joinpath(directory, name).read_text(encoding="utf-8")


def render_prompt(name: str, **values: str) -> tuple[str, str]:
    prompt = package_text("prompts", f"{name}.md")
    for key, value in values.items():
        prompt = prompt.replace(f"{{{{{{{key}}}}}}}", value)
    if "{{{" in prompt:
        missing = sorted({part.split("}}}", 1)[0] for part in prompt.split("{{{")[1:]})
        raise ValueError(f"提示词缺少变量：{', '.join(missing)}")
    system, marker, user = prompt.partition("===USER===")
    return system.strip(), user.strip() if marker else ""
