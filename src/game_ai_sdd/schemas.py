"""各阶段的结构化数据模型（Pydantic）。LLM 结构化输出与磁盘 JSON 共用这一套。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


# ---------------- clarify ----------------
class ClarifyQuestion(BaseModel):
    id: str = Field(description="问题编号，如 Q1")
    topic: str = Field(description="所属维度：核心循环/操作/数值/胜负条件/美术表现/平台性能/范围 等")
    question: str = Field(description="需要澄清的具体问题，一句话")
    options: list[str] = Field(default_factory=list, description="2-4 个候选答案")
    recommended: str = Field(description="推荐答案（自动模式会直接采用）")
    impact: str = Field(description="不澄清会影响什么")


class ClarifyResult(BaseModel):
    questions: list[ClarifyQuestion] = Field(default_factory=list, description="最多 5 个，按影响从大到小排序；无歧义时为空")


# ---------------- review ----------------
class ReviewResult(BaseModel):
    passed: bool = Field(description="是否达到进入下一阶段的标准")
    score: int = Field(ge=1, le=10, description="1-10 质量分")
    issues: list[str] = Field(default_factory=list, description="具体问题清单，每条指出位置与原因")
    feedback: str = Field(default="", description="给作者的修改指令；passed=true 时可为空")


# ---------------- tasks ----------------
TaskKind = Literal["setup", "config", "core", "gameplay", "ui", "editor", "test", "polish"]


class DevTask(BaseModel):
    id: str = Field(description="任务编号，T001 起递增")
    title: str = Field(description="动词开头的任务标题")
    kind: TaskKind = Field(description="任务类别")
    story: str | None = Field(default=None, description="关联的用户故事编号，如 US1；基础任务可为空")
    covers: list[str] = Field(default_factory=list, description="覆盖的验收标准编号，如 AC-1.1")
    files: list[str] = Field(description="本任务新建或修改的文件，必须以 Assets/ 开头")
    depends_on: list[str] = Field(default_factory=list, description="依赖的任务编号")
    parallel: bool = Field(default=False, description="能否与同阶段其他任务并行（不共享文件）")
    details: str = Field(description="实现要点：类、公开 API、关键算法、需读取的配置项")
    done_when: str = Field(description="可验证的完成标准")
    status: Literal["pending", "done", "failed"] = "pending"

    @field_validator("files")
    @classmethod
    def _files_non_empty(cls, v: list[str]) -> list[str]:
        if not v:
            raise ValueError("files 不能为空")
        return [p.strip().replace("\\", "/") for p in v]


class TaskList(BaseModel):
    tasks: list[DevTask]


# ---------------- analyze ----------------
Severity = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]


class Finding(BaseModel):
    severity: Severity
    category: str = Field(description="coverage/consistency/constitution/ambiguity/dependency/scope")
    location: str = Field(description="涉及的文件或条目，如 spec.md#US2、T005")
    message: str
    suggestion: str = ""


class AnalysisResult(BaseModel):
    findings: list[Finding] = Field(default_factory=list)
    summary: str = ""
