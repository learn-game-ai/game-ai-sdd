"""Game AI SDD package and command-line entry point."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

import typer
from rich.console import Console

app = typer.Typer(
    add_completion=False,
    context_settings={"help_option_names": ["-h", "--help"]},
    help="Game AI SDD - Unity 游戏规格驱动开发工具。",
)
console = Console()


def _version() -> str:
    try:
        return version("game-ai-sdd")
    except PackageNotFoundError:
        return "0.1.0"


@app.callback(invoke_without_command=True)
def cli(
    ctx: typer.Context,
    show_version: bool = typer.Option(
        False,
        "--version",
        "-V",
        help="显示版本并退出。",
    ),
) -> None:
    """运行 Game AI SDD 命令行工具。"""
    if show_version:
        console.print(_version())
        raise typer.Exit()

    if ctx.invoked_subcommand is None:
        console.print(ctx.get_help())


def main() -> None:
    """启动命令行入口。"""
    app(prog_name="game-ai-sdd")


__all__ = ["app", "main"]
