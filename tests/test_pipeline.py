from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from game_ai_sdd.cli import app
from game_ai_sdd.pipeline import Pipeline
from game_ai_sdd.config import Settings
from game_ai_sdd.workspace import Workspace, parse_file_blocks

runner = CliRunner()


def test_parse_file_blocks() -> None:
    text = """### FILE: Assets/Game/Test.cs
```csharp
public class Test {}
```

### FILE: Assets/Game/config.json
```json
{"enabled": true}
```"""
    assert parse_file_blocks(text) == {
        "Assets/Game/Test.cs": "public class Test {}",
        "Assets/Game/config.json": '{"enabled": true}',
    }


def test_offline_pipeline_until_plan(tmp_path: Path) -> None:
    result = runner.invoke(app, ["init", "-p", str(tmp_path)])
    assert result.exit_code == 0, result.output

    result = runner.invoke(
        app,
        [
            "run",
            "一个左右移动躲避障碍的游戏",
            "--name",
            "dodge",
            "--offline",
            "--until",
            "plan",
            "-p",
            str(tmp_path),
        ],
    )
    assert result.exit_code == 0, result.output
    feature = tmp_path / "specs" / "001-dodge"
    assert (feature / "spec.md").exists()
    assert (feature / "plan.md").exists()
    assert not (feature / "tasks.json").exists()
    assert "- 状态：partial" in (feature / "report.md").read_text(encoding="utf-8")


def test_offline_pipeline_end_to_end_and_resume(tmp_path: Path) -> None:
    assert runner.invoke(app, ["init", "-p", str(tmp_path)]).exit_code == 0
    result = runner.invoke(
        app,
        [
            "run",
            "一个左右移动躲避障碍的游戏",
            "--name",
            "dodge",
            "--offline",
            "-p",
            str(tmp_path),
        ],
    )
    assert result.exit_code == 0, result.output

    feature = tmp_path / "specs" / "001-dodge"
    tasks = json.loads((feature / "tasks.json").read_text(encoding="utf-8"))
    compile_result = json.loads(
        (feature / "compile.json").read_text(encoding="utf-8")
    )
    assert all(task["status"] == "done" for task in tasks["tasks"])
    assert compile_result["ok"] is True
    assert (tmp_path / "Assets/BlockDodge/Scripts/Core/GameRules.cs").exists()
    assert "- 状态：done" in (feature / "report.md").read_text(encoding="utf-8")

    result = runner.invoke(
        app, ["resume", "001", "--offline", "-p", str(tmp_path)]
    )
    assert result.exit_code == 0, result.output
    assert "done" in result.output


def test_workspace_accepts_string_path(tmp_path: Path) -> None:
    ws = Workspace(str(tmp_path))  # type: ignore[arg-type]
    assert ws.root == tmp_path.resolve()
    pipeline = Pipeline(ws, Settings(offline=True))
    assert pipeline.workspace.root == tmp_path.resolve()
