---
name: cmd-feature
description: 在概念设计完成后、编写模块规范前拆分功能模块，明确职责边界、依赖关系和构建顺序。用于创建或调整功能图，产出 `docs/feature.md`。
---

# 功能模块拆分

调用 [feature-map 技能](../skills/feature-map/SKILL.md)，依据概念设计 `docs/concept.md` 文档创建或更新功能图。

## 输入

使用项目中已明确的概念设计 `docs/concept.md` 文档作为本次输入。未提供时，提示用户先完成概念设计。

## 执行

1. 读取项目根目录下的 [feature-map 技能](../skills/feature-map/SKILL.md)。
2. 按技能中的流程完成功能模块拆分、依赖分析、构建顺序整理和文件保存。拆分原则、产物格式及审核要求均以技能为准。
3. 返回 `docs/feature.md` 的链接，简要说明模块划分和构建顺序，并按技能要求提交用户审核。
