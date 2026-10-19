"""LangGraph workflow for generating a Unity prototype from a game idea."""

from __future__ import annotations

import json
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Generator

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from .config import Settings
from .llm import LLMClient, LLMOutputError, strip_outer_fence
from .prompting import package_text, render_prompt
from .schemas import AnalysisResult, ClarifyResult, ReviewResult, TaskList
from .state import SDDState
from .validators import CompileReport, compile_csharp, topo_order, validate_tasks
from .workspace import Workspace, format_file_block, parse_file_blocks

STAGES = ("spec", "plan", "tasks", "analyze", "implement")


class PipelineError(RuntimeError):
    """The workflow cannot continue without correcting an artifact."""


def task_markdown(task_list: TaskList) -> str:
    lines = ["# 开发任务", ""]
    for task in task_list.tasks:
        marker = "x" if task.status == "done" else " "
        lines.extend(
            [
                f"## [{marker}] {task.id} {task.title}",
                f"- **类别**：{task.kind}" + (f" · {task.story}" if task.story else ""),
                f"- **文件**：{', '.join(f'`{path}`' for path in task.files)}",
                f"- **依赖**：{', '.join(task.depends_on) if task.depends_on else '无'}",
                f"- **覆盖**：{', '.join(task.covers) if task.covers else '无'}",
                f"- **实现要点**：{task.details}",
                f"- **完成标准**：{task.done_when}",
                "",
            ]
        )
    return "\n".join(lines)


@dataclass
class Pipeline:
    workspace: Workspace
    settings: Settings

    def __post_init__(self) -> None:
        self.client = LLMClient(self.settings)

    @property
    def constitution(self) -> str:
        if not self.workspace.constitution_path.exists():
            raise FileNotFoundError("项目尚未初始化，请先运行 `game-ai-sdd init`。")
        return self.workspace.constitution_path.read_text(encoding="utf-8")

    def _write_tasks(self, feature_dir: str, tasks: TaskList) -> None:
        self.workspace.write_json(feature_dir, "tasks.json", tasks.model_dump())
        self.workspace.write_doc(feature_dir, "tasks.md", task_markdown(tasks))

    def _review(
        self,
        state: SDDState,
        stage: str,
        artifact: str,
        context: str,
        validation: str = "通过",
        revision: int = 0,
    ) -> ReviewResult:
        rubrics = {
            "spec": "用户故事、验收标准、规则、数值和范围完整且可测试。",
            "plan": "类、路径、API、配置、场景搭建和测试策略完整覆盖规格。",
            "tasks": "任务可独立执行，依赖无环，文件与方案一致，完整覆盖所有 AC。",
        }
        system, user = render_prompt(
            "review",
            stage_name=stage,
            rubric=rubrics[stage],
            constitution=self.constitution,
            context=context,
            validation=validation,
            artifact=artifact,
        )
        result = self.client.structured(ReviewResult, system, user, role="review")
        review_dir = self.workspace.feature_path(state["feature_dir"]) / "reviews"
        review_dir.mkdir(parents=True, exist_ok=True)
        (review_dir / f"{stage}-{revision + 1}.json").write_text(
            result.model_dump_json(indent=2) + "\n", encoding="utf-8"
        )
        return result

    def clarify(self, state: SDDState) -> dict:
        system, user = render_prompt(
            "clarify", constitution=self.constitution, idea=state["idea"]
        )
        result = self.client.structured(ClarifyResult, system, user)
        answers = [
            {"id": item.id, "question": item.question, "answer": item.recommended}
            for item in result.questions
        ]
        lines = ["# 澄清结论", ""]
        if answers:
            for item in answers:
                lines.extend(
                    [f"## {item['id']} {item['question']}", f"采用：{item['answer']}", ""]
                )
        else:
            lines.append("当前创意没有阻塞规格编写的关键歧义。")
        self.workspace.write_doc(state["feature_dir"], "clarifications.md", "\n".join(lines))
        return {"clarifications": answers, "status": "running"}

    def spec(self, state: SDDState) -> dict:
        previous = ""
        revisions = dict(state.get("revisions", {}))
        artifact = ""
        for attempt in range(self.settings.max_revisions + 1):
            system, user = render_prompt(
                "specify",
                constitution=self.constitution,
                template=package_text("templates", "spec.md"),
                idea=state["idea"],
                clarifications=json.dumps(
                    state.get("clarifications", []), ensure_ascii=False, indent=2
                ),
                previous=previous,
            )
            artifact = strip_outer_fence(self.client.text(system, user))
            review = self._review(
                state, "spec", artifact, state["idea"], revision=attempt
            )
            if review.passed:
                break
            revisions["spec"] = attempt + 1
            previous = f"# 上次评审反馈\n{review.feedback}"
        else:
            raise PipelineError("spec 在最大返修次数内未通过评审。")
        self.workspace.write_doc(state["feature_dir"], "spec.md", artifact)
        return {"spec": artifact, "revisions": revisions}

    def plan(self, state: SDDState) -> dict:
        previous = ""
        revisions = dict(state.get("revisions", {}))
        artifact = ""
        for attempt in range(self.settings.max_revisions + 1):
            system, user = render_prompt(
                "plan",
                constitution=self.constitution,
                template=package_text("templates", "plan.md"),
                spec=state["spec"],
                previous=previous,
            )
            artifact = strip_outer_fence(self.client.text(system, user))
            review = self._review(
                state, "plan", artifact, state["spec"], revision=attempt
            )
            if review.passed:
                break
            revisions["plan"] = attempt + 1
            previous = f"# 上次评审反馈\n{review.feedback}"
        else:
            raise PipelineError("plan 在最大返修次数内未通过评审。")
        self.workspace.write_doc(state["feature_dir"], "plan.md", artifact)
        return {"plan": artifact, "revisions": revisions}

    def tasks(self, state: SDDState) -> dict:
        previous = ""
        revisions = dict(state.get("revisions", {}))
        task_list: TaskList | None = None
        problems: list[str] = []
        for attempt in range(self.settings.max_revisions + 1):
            system, user = render_prompt(
                "tasks",
                constitution=self.constitution,
                spec=state["spec"],
                plan=state["plan"],
                previous=previous,
            )
            task_list = self.client.structured(TaskList, system, user)
            data = [task.model_dump() for task in task_list.tasks]
            problems = validate_tasks(data, state["spec"])
            validation = "通过" if not problems else "\n".join(f"- {p}" for p in problems)
            review = self._review(
                state,
                "tasks",
                json.dumps(task_list.model_dump(), ensure_ascii=False, indent=2),
                state["spec"] + "\n\n" + state["plan"],
                validation,
                revision=attempt,
            )
            if not problems and review.passed:
                break
            revisions["tasks"] = attempt + 1
            previous = "# 上次校验与评审反馈\n" + validation + "\n" + review.feedback
        else:
            raise PipelineError("tasks 在最大返修次数内未通过校验和评审。")
        assert task_list is not None
        self._write_tasks(state["feature_dir"], task_list)
        return {
            "tasks": [task.model_dump() for task in task_list.tasks],
            "revisions": revisions,
        }

    def analyze(self, state: SDDState) -> dict:
        problems = validate_tasks(state["tasks"], state["spec"])
        system, user = render_prompt(
            "analyze",
            constitution=self.constitution,
            validation="\n".join(problems) or "通过",
            spec=state["spec"],
            plan=state["plan"],
            tasks=json.dumps(state["tasks"], ensure_ascii=False, indent=2),
        )
        result = self.client.structured(AnalysisResult, system, user, role="review")
        lines = ["# 跨文档一致性分析", "", result.summary, ""]
        for finding in result.findings:
            lines.extend(
                [
                    f"## {finding.severity} · {finding.category}",
                    f"- 位置：{finding.location}",
                    f"- 问题：{finding.message}",
                    f"- 建议：{finding.suggestion}",
                    "",
                ]
            )
        if not result.findings:
            lines.append("未发现阻塞实现的问题。")
        self.workspace.write_doc(state["feature_dir"], "analysis.md", "\n".join(lines))
        blocking = [f for f in result.findings if f.severity in ("CRITICAL", "HIGH")]
        if problems or blocking:
            messages = problems + [f"{f.location}: {f.message}" for f in blocking]
            raise PipelineError("编码前分析未通过：\n- " + "\n- ".join(messages))
        return {"analysis": result.model_dump()}

    def _existing_code(self, files: list[str]) -> str:
        blocks = []
        for path in files:
            content = self.workspace.read_code(path)
            if content is not None:
                blocks.append(format_file_block(path, content))
        return "\n\n".join(blocks) or "无"

    def _apply_blocks(
        self, text: str, allowed: set[str] | None = None
    ) -> list[str]:
        blocks = parse_file_blocks(text)
        if not blocks:
            raise LLMOutputError("模型没有返回任何 FILE 文件块。")
        unexpected = sorted(set(blocks) - allowed) if allowed is not None else []
        if unexpected:
            raise LLMOutputError(f"模型返回了未声明的文件：{unexpected}")
        return [self.workspace.write_code(path, body) for path, body in blocks.items()]

    def _compile_files(self, generated: list[str]) -> list[str]:
        if self.settings.compile_scope == "assets":
            assets = self.workspace.root / "Assets"
            return [self.workspace.rel(path) for path in assets.rglob("*.cs")] if assets.exists() else []
        return generated

    def _fix(
        self, generated: list[str], report: CompileReport
    ) -> tuple[list[str], CompileReport, int]:
        attempts = 0
        while not report.ok and attempts < self.settings.max_fix_attempts:
            relevant = sorted(
                {item.file for item in report.blocking() if item.file.startswith("Assets/")}
            )
            if not relevant:
                break
            system, user = render_prompt(
                "fix",
                constitution=self.constitution,
                errors="\n".join(item.short() for item in report.blocking()),
                files=self._existing_code(relevant),
            )
            changed = self._apply_blocks(
                self.client.text(system, user, role="code"), set(relevant)
            )
            generated = list(dict.fromkeys([*generated, *changed]))
            attempts += 1
            report = compile_csharp(
                self.workspace.root, self._compile_files(generated), self.settings
            )
        return generated, report, attempts

    def implement(self, state: SDDState) -> dict:
        task_list = TaskList.model_validate({"tasks": state["tasks"]})
        persisted = self.workspace.read_doc(state["feature_dir"], "tasks.json")
        if persisted is not None:
            disk_tasks = TaskList.model_validate_json(persisted)
            if [task.id for task in disk_tasks.tasks] == [
                task.id for task in task_list.tasks
            ]:
                task_list = disk_tasks
        generated = list(state.get("generated_files", []))
        for task_data in topo_order([task.model_dump() for task in task_list.tasks]):
            task = next(item for item in task_list.tasks if item.id == task_data["id"])
            existing = [path for path in task.files if self.workspace.read_code(path) is not None]
            if task.status == "done" and len(existing) == len(task.files):
                generated = list(dict.fromkeys([*generated, *existing]))
                continue
            system, user = render_prompt(
                "implement",
                constitution=self.constitution,
                task=json.dumps(task.model_dump(), ensure_ascii=False, indent=2),
                plan=state["plan"],
                existing=self._existing_code(list(dict.fromkeys([*generated, *task.files]))),
            )
            text = self.client.text(system, user, role="code")
            blocks = parse_file_blocks(text)
            missing = sorted(set(task.files) - set(blocks))
            if missing:
                raise LLMOutputError(f"{task.id} 未返回完整文件：{missing}")
            written = self._apply_blocks(text, set(task.files))
            generated = list(dict.fromkeys([*generated, *written]))
            task.status = "done"
            self._write_tasks(state["feature_dir"], task_list)

        report = compile_csharp(
            self.workspace.root, self._compile_files(generated), self.settings
        )
        generated, report, attempts = self._fix(generated, report)
        self.workspace.write_doc(
            state["feature_dir"], "compile.log", report.raw_output or report.summary()
        )
        self.workspace.write_json(state["feature_dir"], "compile.json", report.to_dict())
        if not report.ok:
            raise PipelineError(
                f"代码校验未通过（自动修复 {attempts} 次）：{report.summary()}"
            )
        return {
            "tasks": [task.model_dump() for task in task_list.tasks],
            "generated_files": generated,
            "compile": report.to_dict(),
            "fix_attempts": attempts,
        }

    def report(self, state: SDDState) -> dict:
        complete = state.get("until") in (None, "implement") and bool(
            state.get("compile")
        )
        status = "done" if complete else "partial"
        compile_data = state.get("compile", {})
        lines = [
            "# Game AI SDD 生成报告",
            "",
            f"- 状态：{status}",
            f"- 功能目录：`{state['feature_dir']}`",
            f"- 停止阶段：{state.get('until') or 'implement'}",
            f"- 任务数：{len(state.get('tasks', []))}",
            f"- 生成文件数：{len(state.get('generated_files', []))}",
            f"- 代码校验：{compile_data.get('status', '未执行')}",
            f"- 自动修复次数：{state.get('fix_attempts', 0)}",
            "",
            "## 产物",
            "",
            "- `idea.md` / `clarifications.md` / `spec.md`",
            "- `plan.md` / `tasks.md` / `tasks.json` / `analysis.md`",
        ]
        if complete:
            lines.extend(["- `compile.json` / `compile.log`", "- Unity 代码位于 `Assets/`"])
        path = self.workspace.write_doc(state["feature_dir"], "report.md", "\n".join(lines))
        return {"status": status, "report_path": self.workspace.rel(path)}

    def _next(self, stage: str, next_stage: str):
        def route(state: SDDState) -> str:
            return "report" if state.get("until") == stage else next_stage

        return route

    def graph(self, checkpointer: SqliteSaver | None = None):
        builder = StateGraph(SDDState)
        builder.add_node("clarify", self.clarify)
        builder.add_node("spec", self.spec)
        builder.add_node("plan", self.plan)
        builder.add_node("tasks", self.tasks)
        builder.add_node("analyze", self.analyze)
        builder.add_node("implement", self.implement)
        builder.add_node("report", self.report)
        builder.add_edge(START, "clarify")
        builder.add_edge("clarify", "spec")
        builder.add_conditional_edges("spec", self._next("spec", "plan"))
        builder.add_conditional_edges("plan", self._next("plan", "tasks"))
        builder.add_conditional_edges("tasks", self._next("tasks", "analyze"))
        builder.add_conditional_edges("analyze", self._next("analyze", "implement"))
        builder.add_edge("implement", "report")
        builder.add_edge("report", END)
        return builder.compile(checkpointer=checkpointer)

    @contextmanager
    def checkpointed_graph(self) -> Generator[Any, None, None]:
        self.workspace.ensure()
        with SqliteSaver.from_conn_string(str(self.workspace.checkpoint_db)) as saver:
            yield self.graph(saver)

    def run(self, initial: SDDState) -> SDDState:
        config = {"configurable": {"thread_id": initial["feature_dir"]}}
        with self.checkpointed_graph() as graph:
            return graph.invoke(initial, config=config)

    def resume(self, feature_dir: str) -> SDDState:
        config = {"configurable": {"thread_id": feature_dir}}
        with self.checkpointed_graph() as graph:
            snapshot = graph.get_state(config)
            if not snapshot.values:
                raise FileNotFoundError(f"{feature_dir} 没有可恢复的 checkpoint。")
            if not snapshot.next:
                return snapshot.values
            return graph.invoke(None, config=config)


def create_feature(
    workspace: Workspace, idea: str, name: str | None, until: str | None
) -> SDDState:
    if until not in (*STAGES, None):
        raise ValueError(f"until 必须是 {STAGES} 之一。")
    feature = workspace.new_feature_dir(name or idea.splitlines()[0])
    feature_dir = workspace.rel(feature)
    workspace.write_doc(feature_dir, "idea.md", idea)
    return {
        "idea": idea,
        "mode": "auto",
        "feature_dir": feature_dir,
        "until": until,
        "feedback": {},
        "revisions": {},
        "review_log": [],
        "generated_files": [],
        "fix_attempts": 0,
        "status": "running",
    }
