# 实现计划： [功能名称]

**分支**: `[###-module-id]` | **日期**: [DATE] | **规范**: [link]

**输入**: 从文档`docs/<module-id>/spec.md` 中提取的功能规范

## 概要

[摘自功能规范：核心需求 + 研究阶段确定的技术方案]

## 技术上下文

<!--
  需执行操作：请将本节内容替换为项目的具体技术细节。此处提供的结构仅供参考，旨在引导迭代过程。
-->

**语言/版本号**: [例如：C# 7.0]

**主要依赖项**: [例如：FastAPI, UIKit, LLVM 或“待明确”]

**存储**: [如果需要, 例如：PostgreSQL, CoreData, files or N/A]

**测试**: [例如：pytest, XCTest, cargo test 或“待明确”]

**目标平台**: [例如：iOS 15+, WASM 或“待明确”]

**项目类型**: [例如：mobile-app/desktop-app 或“待明确”]

**性能目标**: [根据领域而定, 例如：1000 req/s, 10k lines/sec, 60 fps 或“待明确”]

**约束**: [根据领域而定, 例如：<200ms p95, <1000MB memory, offline-capable 或“待明确”]

**规模/范围**: [根据领域而定, 例如：10k users, 1M LOC, 50 screens 或“待明确”]

## 合法性检查

*GATE: 必须在“第 0 阶段：研究”之前通过。在“第 1 阶段：设计”之后需再次核查。*

[[根据 `docs/constitution.md` 中确定的规范检查]]

## 项目结构

### 文档（此功能）

```text
docs/<module-id>/
├── plan.md              # This file (__SPECKIT_COMMAND_PLAN__ command output)
├── research.md          # “第 0 阶段调研“产物 
├── data-model.md        # “第 1 阶段设计“产物
├── quickstart.md        # “第 1 阶段设计“产物
├── tasks.md             # “第 2 阶段任务“产物
```

### 源代码（仓库根目录）
<!--
  需要执行的操作：将下方的占位结构替换为该功能实际采用的目录布局。 请删除未使用的选项，并将所选结构展开为真实的路径（例如：apps/admin、packages/something）。 最终提交的方案中不得包含“选项”标签。
-->

```text
# [若未使用，请删除] 方案 1：单一项目（默认）
src/
├── models/
├── services/
├── cli/
└── lib/

tests/
├── contract/
├── integration/
└── unit/

**结构决策**: [记录所选结构，并引用前文确定的实际目录]

## 复杂性追踪

> **仅在“架构准则检查”（Constitution Check）发现必须说明理由的违规项时填写**

| 违规项 | 必要性说明 | 舍弃更简单方案的原因 |
|-----------|------------|-------------------------------------|
| [例如：第 4 个项目] | [当前需求] | [为何 3 个项目无法满足需求] |
| [例如：仓储模式（Repository pattern）] | [具体问题] | [为何直接访问数据库无法满足需求] |