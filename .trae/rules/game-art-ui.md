---
name: game-art-ui
description: 游戏美术与 UI 规则
alwaysApply: true
---

# 游戏美术与 UI 规则

- 新功能、重大视觉方向、新页面、重大 UI 流程或共享资产/组件变更，必须先通过`/cmd-spec`和`/cmd-plan`门禁；概念、灰盒、线框或样板页未批准时，不得进入高成本细化或批量生产。
- 纯美术资产使用`game-art-engineering`；纯 UI 页面、布局和交互使用`game-ui-engineering`；同时涉及两者时，前者负责资产制作与技术验收，后者负责信息层级、布局、状态、输入和无障碍。
- 需要在 Unity 中创建或修改 GameObject、Scene、Prefab、材质、灯光、Importer、Canvas、UIDocument 或运行测试时，同时使用`unity-skills`；涉及 Hamlet SDK、平台输入、玩家数据、Avatar/Pet 或网络模式时，同时使用`hamlet-skill`。
- 涉及新行为、状态管理、导入工具或缺陷修复时使用`test-driven-development`；多文件交付使用`incremental-implementation`。不得为单一页面或资产另建与项目并行的主题、输入、状态管理、资源加载、Shader 或材质体系。
- 美术资产必须记录用途、视觉基准、技术边界、依赖、文件链路和验收证据；保持源文件、交换文件、Unity 资产、`.meta`及 Prefab/场景引用可追溯，不得手工改写 GUID。
- UI 必须记录玩家任务、入口与退出、信息层级、状态、数据所有权、输入、适配、依赖和验收证据；覆盖适用的默认、加载、空、错误、禁用、离线和提交中状态，以及焦点恢复和异常路径。
- 布局至少检查规范要求的最小、典型和最大视口、安全区、最长本地化文本和目标输入设备；关键语义不得只依赖颜色、动画、悬停或音效。
- 不直接修改所有权不明的共享骨架、材质、Shader、动画控制器、图集、字体、主题、输入映射、基础组件或主 Prefab。删除、迁移、批量重导入、替换字体或改变全局缩放与渲染管线前必须获得明确批准。
- 性能结论必须来自相同设备、场景、镜头、数据、分辨率和质量档位下的可重复测量；不得用经验预算或 Editor 流畅度代替 Profiler、Frame Debugger、Memory Profiler 或目标设备证据。