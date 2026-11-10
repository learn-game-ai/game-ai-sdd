# 项目开发约定

## 适用范围

本文件适用于本仓库内基于 Unity 和`抖音虚拟创作平台 SDK`的游戏项目开发，也规定 AI Agent 使用`.trae/commands`、`.trae/agents`和`.trae/skills`时的工作方式。

## 规则来源与优先级

1. 用户在当前任务中的明确要求。
2. 本文件`AGENTS.md`。
3. 已确认的项目宪法：`docs/constitution.md`，作为项目设计与技术决策的最高准则。
4. `.trae/commands/<command>.md`中的命令流程。
5. `.trae/skills/<skill>/SKILL.md`及其按需引用的文档。
6. `.trae/rules/<rule>.md`中的规则。
7. 代码库现有实现、测试和工程惯例。
8. 已批准的规范与计划：`docs/*.md`。

## 开发生命周期

开发按“概念设计和修改 → 建立项目宪法 → 生成功能图 → 按模块规范驱动开发”推进。概念明确体验与范围，宪法确立决策原则与质量门槛，功能图确定模块与构建顺序，各模块依次完成规范、计划、任务和实现。

### 1. 概念设计和修改

通过 `/cmd-concept-design` 创建概念方案，通过 `/cmd-concept-modify` 修改已有方案，均使用 `concept-design` 维护 `docs/concept.md`。

- 基于**一句话需求、竞品、新增特性**明确目标用户、核心能力、参考借鉴与本次变化；暂无竞品或无新增特性时明确说明。
- 完成核心循环、关键体验、UI 与美术方向及范围，形成可供功能拆分的需求依据。
- 修改时记录差异及影响，沿用未变更内容的有效确认；概念阶段不拆实现任务。

### 2. 建立项目宪法

概念确认后，通过 [/cmd-constitution](.trae/commands/cmd-constitution.md) 创建或修订 `docs/constitution.md`。

### 3. 生成功能图

概念与宪法确认后，通过 `/cmd-feature` 与 `feature-map` 生成或更新 `docs/feature.md`。

- 为每个模块分配稳定的模块 ID，明确职责、边界、依赖关系和共享契约所有者。
- 按模块依赖确定构建顺序，作为后续选择模块和推进开发的依据。
- 功能图确认后进入模块开发；概念变化影响模块划分或依赖时，先同步功能图。

### 4. 规范驱动开发

根据已确认的 `docs/feature.md`，按构建顺序，以模块 ID 选择目标模块，分别进入“规范 → 计划 → 任务 → 实现”流程。

| 步骤 | 入口 | 主要内容 |
| --- | --- | --- |
| 规范 | `/cmd-spec` | 使用 `spec-driven-development` 制定目标模块规范，仅覆盖自身目标、边界、接口契约和验收标准；共享规则引用其所有者的定义 |
| 计划 | `/cmd-plan` | 使用 `planning-and-task-breakdown`，依据已批准的模块规范制定实施方案、依赖与验证安排，维护 `docs/plan.md` |
| 任务 | `/cmd-plan` 内的任务拆分 | 将计划拆成可独立验证、可回滚的任务，记录模块 ID、规范条目、依赖与验收，维护 `docs/tasks/todo.md` |
| 实现 | `/cmd-build` 或 `/cmd-build auto` | 使用 `incremental-implementation` 与 `test-driven-development`，按任务逐项实现并验证；涉及 Hamlet SDK 或 Unity 操作时使用对应 Skill |

目标模块及其依赖规范获批后推进计划与任务，计划与任务获批后进入实现。各阶段通过模块 ID、规范路径和条目 ID 保持追踪。

实现过程中完成测试与构建验证，再通过 `/cmd-test`、`/cmd-review` 和 `/cmd-ship` 完成适用的测试、审查与发布决策。范围或契约变化时，先更新受影响的概念、功能图或规范及确认记录，再同步计划、任务和实现。

已有有效确认的阶段产物可直接沿用，从当前模块尚未完成的步骤继续。文档、纯配置或极小且需求完全明确的修改可按适用规则直接处理，保留已有的高风险操作授权与验证要求。

## Unity Editor 自动化

- 用户要求创建或修改 GameObject、Scene、Prefab、脚本、材质、灯光、资源或运行 Unity 测试时，使用`unity-skills`实际操作 Editor。
- 首次操作先访问本地 Unity REST 服务的`/health`，确认端口、`currentMode`、审批状态和`guideMode`。
- 使用`/skills/recommend?intent=...&includeSchema=true`获取能力和参数；参数不确定时必须先 dry-run，不得根据名称猜测调用。
- Approval 模式下遵守授权流程；风险操作不得通过切换模式或拆分调用规避审批。
- 执行后检查编译状态、Console、目标对象/资源和测试结果。仅修改文本文件不等于 Unity 侧验证完成。
