"""Command-line interface for the end-to-end Game AI SDD workflow."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer
from pydantic import ValidationError
from rich.console import Console
from rich.table import Table

from .config import ConfigError, Settings
from .llm import LLMOutputError
from .pipeline import Pipeline, PipelineError, create_feature
from .prompting import package_text
from .schemas import TaskList
from .validators import compile_csharp, validate_tasks
from .workspace import UnsafePathError, Workspace

console = Console()
err_console = Console(stderr=True)

app = typer.Typer(
    add_completion=False,
    context_settings={"help_option_names": ["-h", "--help"]},
    help="Game AI SDD - 从游戏创意生成可运行 Unity 原型。",
)

ProjectOption = Annotated[
    Path,
    typer.Option(
        "--project", "-p", help="Unity 项目根目录。", file_okay=False, resolve_path=True
    ),
]
FeatureArgument = Annotated[
    str, typer.Argument(help="功能编号、目录名或功能目录路径。")
]


def _fail(exc: Exception) -> None:
    err_console.print(f"[red]错误：[/red]{exc}")
    raise typer.Exit(1)


def _feature(ws: Workspace, key: str) -> tuple[Path, str]:
    path = ws.find_feature(key)
    try:
        return path, ws.rel(path)
    except ValueError as exc:
        raise ValueError("功能目录必须位于项目根目录内。") from exc


def _idea_text(value: str) -> str:
    if value.startswith("@"):
        return Path(value[1:]).expanduser().read_text(encoding="utf-8").strip()
    return value.strip()


def _settings(project: Path, offline: bool) -> Settings:
    return Settings.load(project, offline=offline)


def _show_result(ws: Workspace, state: dict) -> None:
    console.print(f"[green]流程完成：[/green]{state.get('status', 'unknown')}")
    console.print(f"功能目录：{ws.root / state['feature_dir']}")
    if state.get("report_path"):
        console.print(f"生成报告：{ws.root / state['report_path']}")
    if state.get("compile"):
        report = state["compile"]
        console.print(
            f"代码校验：{report.get('status')}，"
            f"{len(report.get('errors', []))} 个错误，"
            f"{len(report.get('lint', []))} 个规则提示"
        )


@app.callback(invoke_without_command=True)
def cli(
    ctx: typer.Context,
    show_version: Annotated[
        bool, typer.Option("--version", "-V", help="显示版本并退出。")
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
    force: Annotated[
        bool, typer.Option("--force", help="覆盖已有项目宪章。")
    ] = False,
) -> None:
    """初始化 SDD 工作区和默认项目宪章。"""
    try:
        ws = Workspace(project)
        ws.ensure()
        if ws.constitution_path.exists() and not force:
            raise FileExistsError(
                f"{ws.constitution_path} 已存在；如需覆盖请使用 --force。"
            )
        ws.constitution_path.write_text(
            package_text("templates", "constitution.md").rstrip() + "\n",
            encoding="utf-8",
        )
        console.print(f"[green]已初始化：[/green]{ws.root}")
        console.print(f"项目宪章：{ws.constitution_path}")
    except (OSError, ValueError) as exc:
        _fail(exc)


@app.command("run")
def run_command(
    idea: Annotated[str, typer.Argument(help="游戏创意；使用 @文件路径 读取文件。")],
    project: ProjectOption = Path("."),
    name: Annotated[
        str | None, typer.Option("--name", "-n", help="功能目录名称。")
    ] = None,
    until: Annotated[
        str | None,
        typer.Option(
            "--until",
            help="运行到指定阶段后停止：spec/plan/tasks/analyze/implement。",
        ),
    ] = None,
    offline: Annotated[
        bool,
        typer.Option("--offline", help="使用内置确定性模型，不访问网络。"),
    ] = False,
) -> None:
    """执行从创意、规格、方案、任务到 Unity 代码的完整流程。"""
    try:
        ws = Workspace(project)
        idea_text = _idea_text(idea)
        if not idea_text:
            raise ValueError("游戏创意不能为空。")
        settings = _settings(ws.root, offline)
        initial = create_feature(ws, idea_text, name, until)
        console.print(f"开始生成：{initial['feature_dir']}")
        state = Pipeline(ws, settings).run(initial)
        _show_result(ws, state)
    except (
        ConfigError,
        FileExistsError,
        FileNotFoundError,
        LLMOutputError,
        OSError,
        PipelineError,
        UnsafePathError,
        ValidationError,
        ValueError,
    ) as exc:
        _fail(exc)


@app.command("resume")
def resume_command(
    feature: FeatureArgument,
    project: ProjectOption = Path("."),
    offline: Annotated[
        bool,
        typer.Option("--offline", help="使用内置确定性模型，不访问网络。"),
    ] = False,
) -> None:
    """从最近的 SQLite checkpoint 恢复失败或中断的流程。"""
    try:
        ws = Workspace(project)
        _, feature_dir = _feature(ws, feature)
        state = Pipeline(ws, _settings(ws.root, offline)).resume(feature_dir)
        _show_result(ws, state)
    except (
        ConfigError,
        FileNotFoundError,
        LLMOutputError,
        OSError,
        PipelineError,
        UnsafePathError,
        ValidationError,
        ValueError,
    ) as exc:
        _fail(exc)


@app.command("status")
def status_command(
    project: ProjectOption = Path("."),
) -> None:
    """列出当前项目中的功能及生成状态。"""
    try:
        ws = Workspace(project)
        ws.ensure()
        table = Table("功能", "规格", "方案", "任务", "分析", "实现", "报告")
        for feature in sorted(path for path in ws.specs_dir.iterdir() if path.is_dir()):
            tasks_path = feature / "tasks.json"
            done = total = 0
            if tasks_path.exists():
                data = json.loads(tasks_path.read_text(encoding="utf-8"))
                items = data.get("tasks", [])
                total = len(items)
                done = sum(item.get("status") == "done" for item in items)
            table.add_row(
                feature.name,
                "是" if (feature / "spec.md").exists() else "否",
                "是" if (feature / "plan.md").exists() else "否",
                f"{done}/{total}" if total else "否",
                "是" if (feature / "analysis.md").exists() else "否",
                "是" if (feature / "compile.json").exists() else "否",
                "是" if (feature / "report.md").exists() else "否",
            )
        console.print(table)
    except (json.JSONDecodeError, OSError, ValueError) as exc:
        _fail(exc)


@app.command("validate")
def validate_command(
    feature: FeatureArgument,
    project: ProjectOption = Path("."),
) -> None:
    """重新执行任务覆盖检查、Unity 静态规则和可用的 C# 编译检查。"""
    try:
        ws = Workspace(project)
        _, feature_dir = _feature(ws, feature)
        feature_path = ws.feature_path(feature_dir)
        spec = (feature_path / "spec.md").read_text(encoding="utf-8")
        tasks = TaskList.model_validate_json(
            (feature_path / "tasks.json").read_text(encoding="utf-8")
        )
        problems = validate_tasks(
            [task.model_dump() for task in tasks.tasks], spec
        )
        if problems:
            raise PipelineError("任务校验失败：\n- " + "\n- ".join(problems))
        files = sorted(
            ws.rel(path) for path in (ws.root / "Assets").rglob("*.cs")
        )
        report = compile_csharp(ws.root, files, _settings(ws.root, offline=False))
        ws.write_json(feature_dir, "compile.json", report.to_dict())
        ws.write_doc(feature_dir, "compile.log", report.raw_output or report.summary())
        console.print("[green]任务校验通过。[/green]")
        console.print(f"代码校验：{report.summary()}")
        if not report.ok:
            raise typer.Exit(1)
    except typer.Exit:
        raise
    except (
        ConfigError,
        FileNotFoundError,
        OSError,
        PipelineError,
        ValidationError,
        ValueError,
    ) as exc:
        _fail(exc)


def main() -> None:
    """Start the command-line application."""
    app(prog_name="game-ai-sdd")
