---
name: project-structure-constraints
description: 项目结构约束文档。
alwaysApply: true
---

## Unity 项目结构约束

```text
AIProject/                     # 项目根目录
├── docs/                      # 文档
│   ├── concept.md             # 概念文档
│   ├── constitution.md        # 项目宪法与最高决策准则
│   ├── feature.md             # 功能图
│   └── <module-id>/           # 模块文档，按规范、规划和实施阶段维护
│       ├── spec.md            # 本模块规范入口、追踪与审批汇总
│       ├── research.md        # 调研文档
│       ├── gdd.md             # 游戏设计
│       ├── ui.md              # UI/UE 设计
│       ├── art.md             # 美术资源设计
│       ├── plan.md            # 技术方案与实施计划
│       ├── tasks.md           # 任务清单
│       ├── data-model.md      # 数据模型文档
│       └── quickstart.md      # 快速启动文档
├── DouyinWorldDebuggerEditor/ # 抖音虚拟资产调试器安装路径
│   └── DouyinWorldDebugger    # 抖音虚拟资产调试器（MacOS）
└── Assets/                    # 资产
    ├── Scenes/                # 场景
    ├── Scripts/               # Lua / C# 代码
    ├── Prefabs/               # Prefab
    ├── Materials/             # 材质
    ├── Textures/              # 贴图
    ├── Shaders/               # Shader
    ├── Models/                # 模型
    ├── Audios/                # 音频
    ├── Videos/                # 视频
    └── Fonts/                 # 字体
```

**`docs/`路径均相对于 Unity 项目根目录，不直接将仓库根目录当作 Unity 项目根目录。无法唯一定位时先澄清文档落点，不在猜测的目录写入。**

**Unity: unity2021.3 完成`抖音虚拟创作平台 SDK`插件的安装和配置。**
