---
description: 根据功能规范和项目准则生成技术实现计划、设计文档及含依赖关系的任务清单。
---

# 生成技术计划与任务清单

用法：`/cmd-plan <module-id>` 或 `/cmd-plan docs/<module-id>/spec.md`。

输入：`$ARGUMENTS`，包含模块 ID 或规范路径，以及可选的规划要求。

读取并执行 [planning-and-task-breakdown](../skills/planning-and-task-breakdown/SKILL.md)，根据输入定位模块，以对应的 `spec.md` 和项目 `docs/constitution.md` 为依据，按技能规定的模板、流程和检查要求完成 Phase 0 调研、Phase 1 设计与契约、Phase 2 任务拆解及交付。

用户明确要求仅拆解任务时，按技能规定读取已有设计文档并执行 Phase 2。

产出：`docs/<module-id>/` 下的 `plan.md`、`research.md`、`data-model.md`、`quickstart.md`、`tasks.md` 及适用的 `contracts/` 契约文件。
