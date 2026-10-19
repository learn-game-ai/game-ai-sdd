# 项目宪章（Constitution）

> 所有 SDD 阶段（spec / plan / tasks / implement）都必须遵守本宪章。修改本文件即可调整团队规范，无需改代码。
> 生成于 `game-ai-sdd init`，请按项目实际情况修改。

## 1. 技术栈
- 引擎：Unity 2021.3 LTS 及以上；脚本语言 C# 9（与 Unity 2021.3 编译器一致）。
- 渲染：内置渲染管线或 URP，不在玩法代码里直接依赖具体管线 API。
- 输入：默认使用旧版 Input Manager（`Input.GetAxisRaw`），如项目启用 Input System 需在 plan 中声明。
- UI：正式 UI 使用 uGUI/TextMeshPro；原型阶段允许使用 IMGUI(`OnGUI`) 以避免包依赖。
- 目标平台：在 spec 中声明（默认 PC/WebGL + 移动端触屏可扩展）。

## 2. 目录与命名
- 运行时代码：`Assets/<Game>/Scripts/{Core,Config,Gameplay,UI}/`；编辑器代码：`Assets/<Game>/Scripts/Editor/`；测试：`Assets/<Game>/Tests/EditMode/`。
- 命名空间：`<Game>.<模块>`，例如 `MeteorDodge.Gameplay`。
- 一个文件一个公开类型；`MonoBehaviour` / `ScriptableObject` 类名必须与文件名一致。
- 私有字段 `_camelCase`，序列化私有字段用 `[SerializeField] private`，公开成员 PascalCase。

## 3. 架构铁律
1. **逻辑与表现分离**：规则、数值、状态机写成纯 C# 类（不继承 MonoBehaviour），MonoBehaviour 只做输入、渲染、生命周期胶水。纯 C# 逻辑必须可在 EditMode 单测中运行。
2. **数据驱动**：所有可调数值（速度、血量、刷新间隔、难度曲线）放进 `ScriptableObject` 配置，禁止在逻辑里硬编码魔法数字。
3. **事件解耦**：系统之间通过 C# `event`/`Action` 通信，禁止跨系统直接 `GameObject.Find`。
4. **无热路径分配**：`Update`/`FixedUpdate` 中禁止 `GetComponent`、`Find*`、LINQ、字符串拼接；频繁生成的对象使用对象池。
5. **帧率无关**：移动与计时一律乘 `Time.deltaTime`（或在 FixedUpdate 中使用 `Time.fixedDeltaTime`）。
6. **编辑器隔离**：`UnityEditor` 只能出现在 `Editor/` 目录或 `#if UNITY_EDITOR` 中。
7. **可一键搭建**：每个可玩功能都提供 `Editor` 菜单工具，一键生成演示场景/预制体，保证 QA 无需手工拼场景即可验收。

## 4. 质量门禁
- 生成的所有 C# 必须能在 Unity 引擎程序集上编译通过（零 error）。
- spec 中每条验收标准（AC）至少被一个任务覆盖；核心规则类必须有 EditMode 测试。
- 不引入未在 plan 中声明的第三方包。

## 5. 范围控制
- 只实现 spec 中明确列出的功能；"非目标"中的内容一律不做。
- 美术/音频资源以占位（基础几何体、纯色 Sprite）实现，接口预留替换点。
