# Game AI SDD

Game AI SDD 是一个面向 Unity 游戏原型的规格驱动开发（Specification-Driven
Development，SDD）工具。它通过大语言模型把游戏创意逐步转换为功能规格、
技术方案、开发任务和 Unity C# 代码，并在各阶段加入结构化评审与确定性校验。

当前版本为 `0.1.0`，已实现配置、LLM 接入、数据模型、工作区管理、任务校验、
Unity C# 编译检查、自动修复、LangGraph 流程编排、SQLite checkpoint、最终报告
和可离线运行的端到端 CLI。

## 基础信息

| 项目 | 内容 |
|---|---|
| 包名 | `game-ai-sdd` |
| Python 包 | `game_ai_sdd` |
| 当前版本 | `0.1.0` |
| Python 版本 | `>= 3.12` |
| 包管理与构建 | uv、uv_build |
| LLM 框架 | LangChain、LangGraph |
| 数据校验 | Pydantic 2 |
| CLI 依赖 | Typer、Rich |
| 目标代码环境 | Unity 2021.3+、C# 9 |
| 支持的模型服务 | OpenAI 兼容接口 |

项目的目标流程如下：

```text
游戏创意
  -> 澄清关键歧义
  -> 生成功能规格 spec.md
  -> 生成技术方案 plan.md
  -> 拆分开发任务 tasks.json / tasks.md
  -> 跨文档一致性分析
  -> 逐任务生成 Unity C# 代码
  -> 编译与 Unity 规则校验
  -> 自动修复
```

## 安装与运行

项目推荐使用 [uv](https://docs.astral.sh/uv/) 管理环境：

```bash
uv sync
```

运行 CLI 入口：

```bash
uv run game-ai-sdd
uv run game-ai-sdd --version
```

也可以直接调用模块入口或 `src/main.py`：

```bash
uv run python -m game_ai_sdd
uv run python src/main.py
```

初始化目标 Unity 项目并执行完整流程：

```bash
uv run game-ai-sdd init --project /path/to/unity-project
uv run game-ai-sdd run "俯视角方块躲避不断下落的障碍" \
  --name block-dodge \
  --project /path/to/unity-project
```

`run` 默认执行到代码实现和校验完成。使用 `--until spec|plan|tasks|analyze|implement`
可在指定阶段停止；使用 `@idea.md` 可从文件读取创意。流程失败或中断后可恢复：

```bash
uv run game-ai-sdd resume 001 --project /path/to/unity-project
uv run game-ai-sdd status --project /path/to/unity-project
uv run game-ai-sdd validate 001 --project /path/to/unity-project
```

无 API Key 时，可以用内置确定性模型验证完整安装和工作流：

```bash
uv run game-ai-sdd run "方块躲避游戏" --offline \
  --project /path/to/unity-project
```

## 环境配置

`Settings.load()` 会依次读取目标工作区和当前目录下的 `.env`。`SDD_*` 变量优先，
API Key 和 Base URL 也兼容 OpenAI 标准变量。

```dotenv
SDD_API_KEY=your-api-key
SDD_BASE_URL=https://your-openai-compatible-endpoint/v1
SDD_MODEL=gpt-4o-mini

# 可选：编码和评审使用不同模型
SDD_MODEL_CODE=your-code-model
SDD_MODEL_REVIEW=your-review-model

SDD_TEMPERATURE=0.2
SDD_TIMEOUT=180
SDD_STRUCTURED_METHOD=function_calling
```

主要配置项：

| 变量 | 默认值 | 说明 |
|---|---:|---|
| `SDD_API_KEY` | 无 | 模型服务 API Key；兼容 `OPENAI_API_KEY` |
| `SDD_BASE_URL` | 无 | OpenAI 兼容服务地址；兼容 `OPENAI_BASE_URL` |
| `SDD_MODEL` | `gpt-4o-mini` | 默认模型 |
| `SDD_MODEL_CODE` | 无 | 实现和修复阶段使用的模型 |
| `SDD_MODEL_REVIEW` | 无 | 自动评审使用的模型 |
| `SDD_TEMPERATURE` | `0.2` | 模型温度 |
| `SDD_MAX_TOKENS` | 无 | 单次响应最大 token 数 |
| `SDD_TIMEOUT` | `180` | 模型请求超时秒数 |
| `SDD_STRUCTURED_METHOD` | `function_calling` | 结构化输出方式，可选 `function_calling`、`json_schema`、`json_mode`、`prompt` |
| `SDD_MAX_REVISIONS` | `2` | 自动模式下单阶段最大返修次数 |
| `SDD_MAX_FIX_ATTEMPTS` | `3` | 编译失败后的最大修复次数 |
| `SDD_COMPILE_SCOPE` | `generated` | 编译范围，可选 `generated` 或 `assets` |
| `UNITY_MANAGED_DIR` | 自动发现 | Unity `Managed` 程序集目录 |
| `SDD_EXTRA_REFS` | 无 | 额外程序集路径，以系统路径分隔符分隔 |
| `SDD_NUNIT_DLL` | 自动发现 | NUnit 程序集路径 |
| `SDD_CSHARP_LANGVERSION` | `9.0` | C# 语言版本 |

## 项目结构

```text
SDD/
├── pyproject.toml                  # 项目元数据、依赖和 CLI 入口
├── uv.lock                        # uv 依赖锁文件
├── README.md
└── src/
    └── game_ai_sdd/
        ├── __init__.py             # 包入口与版本
        ├── cli.py                  # init/run/resume/status/validate 命令
        ├── config.py               # 环境变量读取与运行配置
        ├── fake.py                 # 端到端离线模型
        ├── llm.py                  # LLM 创建、调用和结构化输出解析
        ├── pipeline.py             # LangGraph 节点、路由、checkpoint 和报告
        ├── prompting.py            # 提示词资源加载与渲染
        ├── schemas.py              # 澄清、评审、任务、分析的数据模型
        ├── state.py                # LangGraph 流程状态定义
        ├── workspace.py            # 工作区、文件读写和代码块协议
        ├── validators.py           # C# 编译、Unity lint、任务图校验
        ├── prompts/
        │   ├── clarify.md          # 创意澄清提示词
        │   ├── specify.md          # 功能规格生成提示词
        │   ├── plan.md             # 技术方案生成提示词
        │   ├── tasks.md            # 开发任务拆分提示词
        │   ├── analyze.md          # 跨文档一致性分析提示词
        │   ├── review.md           # 阶段质量评审提示词
        │   ├── implement.md        # Unity C# 实现提示词
        │   └── fix.md              # 编译问题修复提示词
        └── templates/
            ├── constitution.md     # 默认项目宪章
            ├── spec.md             # 功能规格模板
            └── plan.md             # 技术方案模板
```

## 代码实现

### 配置管理

`config.py` 使用 `Settings` 数据类集中管理模型、流程和 Unity 校验参数。
`Settings.load()` 支持从 `.env` 和系统环境变量读取配置，并对结构化输出方式、
编译范围以及数值类型进行校验。配置非法时抛出 `ConfigError`，避免错误配置被静默
使用。

### LLM 接入与结构化输出

`llm.py` 通过 `ChatOpenAI` 连接任意 OpenAI 兼容接口，并按用途区分三类模型角色：

- `default`：规格、方案等常规生成任务；
- `code`：Unity C# 实现和修复；
- `review`：质量评审。

`LLMClient` 会按角色缓存模型实例，提供两种调用方式：

- `text()`：返回普通文本；
- `structured()`：按 Pydantic Schema 返回结构化对象。

结构化调用优先使用 LangChain 的 `with_structured_output()`。当模型或网关不支持
工具调用、JSON Schema 等能力时，会降级为“JSON Schema 提示词 + Pydantic
解析”，并在首次解析失败后携带错误信息重试一次。

代码生成不使用 JSON，而采用文件块协议，减少大段 C# 代码的转义问题：

````markdown
### FILE: Assets/MyGame/Scripts/PlayerController.cs
```csharp
// 完整文件内容
```
````

### 结构化数据模型

`schemas.py` 定义了各阶段共享的数据契约：

- `ClarifyResult` / `ClarifyQuestion`：关键玩法歧义及推荐答案；
- `ReviewResult`：阶段是否通过、评分、问题和返修意见；
- `TaskList` / `DevTask`：任务类型、文件、依赖、验收标准覆盖和状态；
- `AnalysisResult` / `Finding`：跨文档问题、严重级别和修复建议。

这些模型既用于校验 LLM 输出，也可直接用于磁盘 JSON 的序列化与反序列化。

### 流程状态

`state.py` 中的 `SDDState` 是可 JSON 序列化的 `TypedDict`，用于承载 LangGraph
节点之间的数据，包括：

- 原始创意、运行模式和停止阶段；
- 宪章、澄清结论、规格、方案、任务和分析结果；
- 评审意见、返修次数和门禁决策；
- 当前任务、生成文件、编译报告和修复次数；
- 最终状态和报告路径。

`pipeline.py` 将澄清、规格、方案、任务、分析、实现和报告装配成 LangGraph。
每次运行以功能目录作为 thread ID 写入 `.sdd/checkpoints.sqlite`；节点抛错或进程
中断后，`resume` 会从最近 checkpoint 继续。规格、方案和任务阶段均经过 LLM 评审，
任务阶段还必须通过确定性覆盖与依赖校验。

### 工作区与文件安全

`workspace.py` 约定目标 Unity 项目的 SDD 目录：

```text
<unity-project>/
├── .sdd/
│   ├── constitution.md
│   └── checkpoints.sqlite
├── specs/
│   └── 001-feature-name/
│       ├── idea.md
│       ├── clarifications.md
│       ├── spec.md
│       ├── plan.md
│       ├── tasks.md
│       ├── tasks.json
│       ├── analysis.md
│       ├── compile.json
│       ├── compile.log
│       ├── report.md
│       └── reviews/
└── Assets/
    └── ...                         # 生成的 Unity 文件
```

`Workspace` 负责创建连续编号的功能目录、查找已有功能、读写文档和 JSON，以及
解析模型返回的文件块。生成代码只能写入 `Assets/`，且仅允许 `.cs`、`.asmdef`、
`.json`、`.md` 和 `.txt` 后缀。绝对路径、`..` 路径穿越和越界路径都会被拒绝。

### 确定性校验

`validators.py` 提供两类不依赖 LLM 的硬校验。

**Unity C# 校验**

- 自动查找 Roslyn `csc` 或 Mono `mcs`；
- 在 macOS、Windows 和 Linux 上尝试定位 Unity Managed 程序集；
- 引用 Unity 引擎、编辑器、项目包和可选 NUnit 程序集；
- 编译生成的 C# 文件并解析 `CSxxxx` 错误和警告；
- 未安装编译器或 Unity 时返回 `skipped`，并说明原因。

同时包含轻量 Unity 静态规则：

- `UNITY001`：`MonoBehaviour`、`ScriptableObject` 等类型必须与文件同名；
- `UNITY002`：运行时代码不能直接引用未隔离的 `UnityEditor`；
- `UNITY101`：提示不要在 `Update` 系列方法中反复执行 `Find` 或 `GetComponent`。

**任务清单校验**

- 检查任务编号是否重复；
- 检查依赖任务是否存在；
- 使用 Kahn 算法检测依赖环；
- 限制任务文件位于 `Assets/`；
- 检查所有验收标准 `AC-x.y` 是否被任务覆盖；
- 检查所有用户故事 `USx` 是否有对应任务；
- 提供依赖拓扑排序。

## 提示词与模板

`prompts/` 覆盖澄清、规格、方案、任务、分析、评审、实现和修复阶段。提示词通过
`{{{variable}}}` 占位符注入宪章、模板、上游文档和校验结果。

默认宪章强调：

- 纯 C# 规则层与 `MonoBehaviour` 表现层分离；
- 可调数值使用 `ScriptableObject`，避免魔法数字；
- 系统之间使用事件解耦；
- 热路径避免查找、组件获取、LINQ 和字符串分配；
- 移动与计时保持帧率无关；
- 编辑器代码与运行时代码隔离；
- 每个功能提供一键搭建演示场景的 Editor 工具；
- 核心规则必须有 EditMode 测试。

## 当前状态与限制

- 已支持从游戏创意到 Unity C# 文件的单命令端到端流程，也支持阶段停止、状态查看、
  重新校验和 checkpoint 恢复。
- 自动模式会采用澄清问题的推荐答案；当前没有交互式逐题问答和人工审批界面。
- Unity 编译校验依赖本机 C#/Mono 编译器和 Unity 安装；缺失时只执行静态规则并
  将编译状态标记为 `skipped`。
- NUnit 或 UnityEditor 引用不可用时，相应测试/Editor 文件会列入
  `compile.json.skipped_files`，报告中会明确说明。
- 离线模型用于安装验证和自动化测试，输出固定的小型示例；实际游戏生成应配置
  OpenAI 兼容模型服务。

运行自动化测试：

```bash
uv run python -m pytest -q
```
