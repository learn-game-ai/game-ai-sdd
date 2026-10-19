"""LangGraph 图状态。所有值都可 JSON 序列化，便于 SQLite checkpoint 断点续跑。"""

from __future__ import annotations

from typing import Any, Literal, TypedDict

Mode = Literal["review", "auto"]
DocStage = Literal["spec", "plan", "tasks"]


class SDDState(TypedDict, total=False):
    # 输入
    idea: str
    mode: Mode
    feature_dir: str  # 相对项目根目录，如 specs/001-meteor-dodge
    until: str | None  # 运行到某阶段后停止：spec/plan/tasks/analyze/implement

    # 文档产物（同时落盘在 feature_dir 下）
    constitution: str
    clarifications: list[dict[str, Any]]  # [{id, question, answer}]
    spec: str
    plan: str
    tasks: list[dict[str, Any]]  # DevTask.model_dump()
    analysis: dict[str, Any]

    # 门禁控制
    feedback: dict[str, str]  # stage -> 最近一次评审/人工意见
    revisions: dict[str, int]  # stage -> 被打回次数
    gate_decision: str  # approve / revise / abort（最近一次门禁结论，供路由使用）
    review_log: list[dict[str, Any]]

    # 实现与校验
    current_task: str | None
    generated_files: list[str]
    compile: dict[str, Any]  # validators.CompileReport.to_dict()
    fix_attempts: int

    status: str  # running / done / aborted / failed
    report_path: str
