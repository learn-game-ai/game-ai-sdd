"""Typer CLI for the sequential Game AI SDD workflow."""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError
from rich.console import Console

from .config import ConfigError, Settings
from .llm import LLMClient, LLMOutputError, strip_outer_fence
from .schemas import TaskList
from .validators import compile_csharp, topo_order, validate_tasks
from .workspace import UnsafePathError, Workspace, parse_file_blocks

console = Console()
err_console = Console(stderr=True)

app = typer.Typer(
    add_completion=False,
    context_settings={"help_option_names": ["-h", "--help"]},
    help="Game AI SDD - Unity 游戏规格驱动开发工具。",
)

ProjectOption = Annotated[
    Path,
    typer.Option("--project", "-p", help="Unity 项目根目录。", file_okay=False, resolve_path=True),
]
FeatureArgument = Annotated[str, typer.Argument(help="功能编号、目录名或功能目录路径。")]


def _package_text(directory: str, name: str) -> str:
    return resources.files("game_ai_sdd").joinpath(directory, name).read_text(encoding="utf-8")


def _render_prompt(name: str, **values: str) -> tuple[str, str]:
    prompt = _package_text("prompts", f"{name}.md")
    for key, value in values.items():
        prompt = prompt.replace(f"{{{{{{{key}}}}}}}", value)
    if "{{{" in prompt:
        missing = sorted({part.split("}}}", 1)[0] for part in prompt.split("{{{")[1:]})
        raise RuntimeError(f"提示词缺少变量：{', '.join(missing)}")
    system, marker, user = prompt.partition("===USER===")
    return system.strip(), user.strip() if marker else ""


def _settings(project: Path) -> Settings:
    return Settings.load(project)


def _feature(ws: Workspace, key: str) -> tuple[Path, str]:
    path = ws.find_feature(key)
    try:
        return path, ws.rel(path)
    except ValueError as exc:
        raise typer.BadParameter("功能目录必须位于项目根目录内。", param_hint="feature") from exc


def _required_doc(ws: Workspace, feature_dir: str, name: str) -> str:
    content = ws.read_doc(feature_dir, name)
    if content is None:
        raise FileNotFoundError(f"缺少 {feature_dir}/{name}，请先运行对应的上游命令。")
    return content


def _constitution(ws: Workspace) -> str:
    if not ws.constitution_path.exists():
        raise FileNotFoundError("项目尚未初始化，请先运行 `game-ai-sdd init`。")
    return ws.constitution_path.read_text(encoding="utf-8")


def _fail(exc: Exception) -> None:
    err_console.print(f"[red]错误：[/red]{exc}")
    raise typer.Exit(1)


def _task_markdown(task_list: TaskList) -> str:
    lines = ["# 开发任务", ""]
    for task in task_list.tasks:
        marker = "x" if task.status == "done" else " "
        story = f" · {task.story}" if task.story else ""
        parallel = " · 可并行" if task.parallel else ""
        lines.extend(
            [
                f"## [{marker}] {task.id} {task.title}",
                f"- **类别**：{task.kind}{story}{parallel}",
                f"- **文件**：{', '.join(f'`{path}`' for path in task.files)}",
                f"- **依赖**：{', '.join(task.depends_on) if task.depends_on else '无'}",
                f"- **覆盖**：{', '.join(task.covers) if task.covers else '无'}",
                f"- **实现要点**：{task.details}",
                f"- **完成标准**：{task.done_when}",
                "",
            ]
        )
    return "\n".join(lines)


def _write_tasks(ws: Workspace, feature_dir: str, task_list: TaskList) -> None:
    ws.write_json(feature_dir, "tasks.json", task_list.model_dump())
    ws.write_doc(feature_dir, "tasks.md", _task_markdown(task_list))


@app.callback(invoke_without_command=True)
def cli(
    ctx: typer.Context,
    show_version: Annotated[
        bool,
        typer.Option("--version", "-V", help="显示版本并退出。"),
    ] = False,
) -> None:
    """运行 Game AI SDD 命令行工具。"""
    if show_version:
        from . import __version__

        console.print(__version__)
        raise typer.Exit()
    if ctx.invoked_subcommand is None:
        console.print(ctx.get_help())


@app.command("init")
def init_command(
    project: ProjectOption = Path("."),
    force: Annotated[bool, typer.Option("--force", help="覆盖已有项目宪章。")] = False,
) -> None:
    """初始化 SDD 工作区和默认项目宪章。"""
    try:
        ws = Workspace(project)
        ws.ensure()
        if ws.constitution_path.exists() and not force:
            raise FileExistsError(f"{ws.constitution_path} 已存在；如需覆盖请使用 --force。")
        ws.constitution_path.write_text(
            _package_text("templates", "constitution.md").rstrip() + "\n",
            encoding="utf-8",
        )
        console.print(f"[green]已初始化：[/green]{ws.root}")
        console.print(f"项目宪章：{ws.constitution_path}")
    except (OSError, ValueError) as exc:
        _fail(exc)


@app.command()
def specify(
    idea: Annotated[str, typer.Argument(help="游戏创意；使用 @文件路径 从文件读取。")],
    project: ProjectOption = Path("."),
    name: Annotated[str | None, typer.Option("--name", "-n", help="功能目录名称。")] = None,
) -> None:
    """根据游戏创意生成功能规格 spec.md。"""
    try:
        ws = Workspace(project)
        constitution = _constitution(ws)
        if idea.startswith("@"):
            idea = Path(idea[1:]).expanduser().read_text(encoding="utf-8").strip()
        if not idea.strip():
            raise ValueError("游戏创意不能为空。")
        system, user = _render_prompt(
            "specify",
            constitution=constitution,
            template=_package_text("templates", "spec.md"),
            idea=idea,
            clarifications="未提供；将未确定的关键规则写入「待确认问题」。",
            previous="",
        )
        artifact = strip_outer_fence(LLMClient(_settings(ws.root)).text(system, user))
        feature = ws.new_feature_dir(name or idea.splitlines()[0])
        feature_dir = ws.rel(feature)
        ws.write_doc(feature_dir, "idea.md", idea)
        ws.write_doc(feature_dir, "spec.md", artifact)
        console.print(f"[green]规格已生成：[/green]{feature / 'spec.md'}")
        console.print(f"功能编号：{feature.name.split('-', 1)[0]}")
    except (ConfigError, FileNotFoundError, LLMOutputError, OSError, ValueError) as exc:
        _fail(exc)


@app.command()
def plan(
    feature: FeatureArgument,
    project: ProjectOption = Path("."),
) -> None:
    """根据 spec.md 生成技术方案 plan.md。"""
    try:
        ws = Workspace(project)
        _, feature_dir = _feature(ws, feature)
        system, user = _render_prompt(
            "plan",
            constitution=_constitution(ws),
            template=_package_text("templates", "plan.md"),
            spec=_required_doc(ws, feature_dir, "spec.md"),
            previous="",
        )
        artifact = strip_outer_fence(LLMClient(_settings(ws.root)).text(system, user))
        path = ws.write_doc(feature_dir, "plan.md", artifact)
        console.print(f"[green]方案已生成：[/green]{path}")
    except (ConfigError, FileNotFoundError, LLMOutputError, OSError, ValueError) as exc:
        _fail(exc)


@app.command()
def tasks(
    feature: FeatureArgument,
    project: ProjectOption = Path("."),
) -> None:
    """根据 spec.md 和 plan.md 生成并校验开发任务。"""
    try:
        ws = Workspace(project)
        _, feature_dir = _feature(ws, feature)
        spec = _required_doc(ws, feature_dir, "spec.md")
        system, user = _render_prompt(
            "tasks",
            constitution=_constitution(ws),
            spec=spec,
            plan=_required_doc(ws, feature_dir, "plan.md"),
            previous="",
        )
        task_list = LLMClient(_settings(ws.root)).structured(TaskList, system, user)
        problems = validate_tasks([task.model_dump() for task in task_list.tasks], spec)
        if problems:
            raise ValueError("任务校验失败：\n- " + "\n- ".join(problems))
        _write_tasks(ws, feature_dir, task_list)
        console.print(f"[green]任务已生成：[/green]{ws.feature_path(feature_dir) / 'tasks.json'}")
        console.print(f"共 {len(task_list.tasks)} 个任务，确定性校验通过。")
    except (
        ConfigError,
        FileNotFoundError,
        LLMOutputError,
        OSError,
        ValidationError,
        ValueError,
    ) as exc:
        _fail(exc)


def _existing_code(ws: Workspace, files: list[str]) -> str:
    blocks: list[str] = []
    for path in files:
        content = ws.read_code(path)
        if content is not None:
            blocks.append(f"### FILE: {path}\n```\n{content.rstrip()}\n```")
    return "\n\n".join(blocks) or "无"


def _compile_files(ws: Workspace, settings: Settings, generated: list[str]) -> list[str]:
    if settings.compile_scope == "assets":
        return [ws.rel(path) for path in (ws.root / "Assets").rglob("*.cs")]
    return generated


def _apply_blocks(ws: Workspace, blocks: dict[str, str], allowed: set[str] | None = None) -> list[str]:
    if not blocks:
        raise LLMOutputError("模型没有返回任何 FILE 文件块。")
    unexpected = sorted(set(blocks) - allowed) if allowed is not None else []
    if unexpected:
        raise LLMOutputError(f"模型返回了当前任务未声明的文件：{unexpected}")
    return [ws.write_code(path, body) for path, body in blocks.items()]


def _fix_compile_errors(
    ws: Workspace,
    settings: Settings,
    client: LLMClient,
    constitution: str,
    generated: list[str],
):
    report = compile_csharp(ws.root, _compile_files(ws, settings, generated), settings)
    attempts = 0
    while not report.ok and attempts < settings.max_fix_attempts:
        blocking = "\n".join(item.short() for item in report.blocking())
        relevant = sorted({item.file for item in report.blocking() if item.file.startswith("Assets/")})
        if not relevant:
            break
        system, user = _render_prompt(
            "fix",
            constitution=constitution,
            errors=blocking,
            files=_existing_code(ws, relevant),
        )
        blocks = parse_file_blocks(client.text(system, user, role="code"))
        changed = _apply_blocks(ws, blocks, set(relevant))
        generated = list(dict.fromkeys([*generated, *changed]))
        attempts += 1
        report = compile_csharp(ws.root, _compile_files(ws, settings, generated), settings)
    return report, generated, attempts


@app.command()
def implement(
    feature: FeatureArgument,
    project: ProjectOption = Path("."),
) -> None:
    """按依赖顺序实现 tasks.json 中尚未完成的任务并校验代码。"""
    try:
        ws = Workspace(project)
        _, feature_dir = _feature(ws, feature)
        constitution = _constitution(ws)
        plan_text = _required_doc(ws, feature_dir, "plan.md")
        tasks_data = json.loads(_required_doc(ws, feature_dir, "tasks.json"))
        task_list = TaskList.model_validate(tasks_data)
        spec = _required_doc(ws, feature_dir, "spec.md")
        problems = validate_tasks([task.model_dump() for task in task_list.tasks], spec)
        if problems:
            raise ValueError("任务校验失败：\n- " + "\n- ".join(problems))

        settings = _settings(ws.root)
        client = LLMClient(settings)
        generated: list[str] = []
        for task_data in topo_order([task.model_dump() for task in task_list.tasks]):
            task = next(item for item in task_list.tasks if item.id == task_data["id"])
            if task.status == "done":
                completed_files = [path for path in task.files if ws.read_code(path) is not None]
                if len(completed_files) == len(task.files):
                    generated.extend(completed_files)
                    continue
                task.status = "pending"
            console.print(f"实现 {task.id}：{task.title}")
            context_files = list(dict.fromkeys([*generated, *task.files]))
            system, user = _render_prompt(
                "implement",
                constitution=constitution,
                task=json.dumps(task.model_dump(), ensure_ascii=False, indent=2),
                plan=plan_text,
                existing=_existing_code(ws, context_files),
            )
            blocks = parse_file_blocks(client.text(system, user, role="code"))
            missing = sorted(set(task.files) - set(blocks))
            if missing:
                raise LLMOutputError(f"{task.id} 未返回完整文件：{missing}")
            written = _apply_blocks(ws, blocks, set(task.files))
            generated = list(dict.fromkeys([*generated, *written]))
            task.status = "done"
            _write_tasks(ws, feature_dir, task_list)

        report, generated, attempts = _fix_compile_errors(
            ws, settings, client, constitution, generated
        )
        ws.write_doc(feature_dir, "compile.log", report.raw_output or report.summary())
        ws.write_json(feature_dir, "compile.json", report.to_dict())
        if not report.ok:
            raise RuntimeError(
                f"代码校验未通过（自动修复 {attempts} 次）：{report.summary()}；"
                f"详情见 {feature_dir}/compile.log"
            )
        console.print(f"[green]实现完成：[/green]{len(generated)} 个文件")
        console.print(f"代码校验：{report.summary()}")
    except (
        ConfigError,
        FileNotFoundError,
        json.JSONDecodeError,
        LLMOutputError,
        OSError,
        RuntimeError,
        UnsafePathError,
        ValidationError,
        ValueError,
    ) as exc:
        _fail(exc)


def main() -> None:
    """启动命令行入口。"""
    app(prog_name="game-ai-sdd")
