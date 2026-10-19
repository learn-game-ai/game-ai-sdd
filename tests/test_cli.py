from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from game_ai_sdd.cli import app
from game_ai_sdd.schemas import DevTask, TaskList
from game_ai_sdd.validators import CompileReport

runner = CliRunner()


def test_init_creates_constitution_and_requires_force(tmp_path: Path) -> None:
    result = runner.invoke(app, ["init", "--project", str(tmp_path)])

    assert result.exit_code == 0
    assert (tmp_path / ".sdd" / "constitution.md").exists()
    assert (tmp_path / "specs").is_dir()

    repeated = runner.invoke(app, ["init", "--project", str(tmp_path)])
    assert repeated.exit_code == 1
    assert "--force" in repeated.output


def test_full_command_chain(monkeypatch, tmp_path: Path) -> None:
    assert runner.invoke(app, ["init", "-p", str(tmp_path)]).exit_code == 0

    spec = """# 功能规格：测试

## 4. 用户故事与验收标准
### US1：移动
- **AC-1.1** Given 已开始 When 玩家输入 Then 位置改变
"""
    plan = "# 技术方案：测试\n\n## 4. 模块与类设计\n"
    code = """### FILE: Assets/Test/Scripts/Core/Mover.cs
```csharp
namespace Test.Core
{
    public sealed class Mover
    {
        public int Value { get; private set; }
        public void Move() => Value++;
    }
}
```"""

    text_replies = iter([spec, plan, code])
    monkeypatch.setattr(
        "game_ai_sdd.cli.LLMClient.text",
        lambda self, system, user, role="default": next(text_replies),
    )
    task_list = TaskList(
        tasks=[
            DevTask(
                id="T001",
                title="实现移动规则",
                kind="core",
                story="US1",
                covers=["AC-1.1"],
                files=["Assets/Test/Scripts/Core/Mover.cs"],
                details="实现 Mover.Move。",
                done_when="调用后 Value 增加。",
            )
        ]
    )
    monkeypatch.setattr(
        "game_ai_sdd.cli.LLMClient.structured",
        lambda self, schema, system, user, role="default": task_list,
    )
    monkeypatch.setattr(
        "game_ai_sdd.cli.compile_csharp",
        lambda root, files, settings: CompileReport(status="passed", files=files),
    )

    specify_result = runner.invoke(
        app,
        ["specify", "一个移动测试", "--name", "movement", "-p", str(tmp_path)],
    )
    assert specify_result.exit_code == 0, specify_result.output

    feature = tmp_path / "specs" / "001-movement"
    assert (feature / "idea.md").exists()
    assert (feature / "spec.md").read_text(encoding="utf-8").startswith("# 功能规格")

    plan_result = runner.invoke(app, ["plan", "001", "-p", str(tmp_path)])
    assert plan_result.exit_code == 0, plan_result.output

    tasks_result = runner.invoke(app, ["tasks", "001", "-p", str(tmp_path)])
    assert tasks_result.exit_code == 0, tasks_result.output
    assert (feature / "tasks.md").exists()

    implement_result = runner.invoke(app, ["implement", "001", "-p", str(tmp_path)])
    assert implement_result.exit_code == 0, implement_result.output
    assert (tmp_path / "Assets/Test/Scripts/Core/Mover.cs").exists()
    assert (feature / "compile.json").exists()

    saved_tasks = json.loads((feature / "tasks.json").read_text(encoding="utf-8"))
    assert saved_tasks["tasks"][0]["status"] == "done"


def test_plan_requires_spec(tmp_path: Path) -> None:
    assert runner.invoke(app, ["init", "-p", str(tmp_path)]).exit_code == 0
    feature = tmp_path / "specs" / "001-empty"
    feature.mkdir(parents=True)

    result = runner.invoke(app, ["plan", "001", "-p", str(tmp_path)])

    assert result.exit_code == 1
    assert "spec.md" in result.output

