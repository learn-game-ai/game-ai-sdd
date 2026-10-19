"""Deterministic offline chat model used for demos and end-to-end tests."""

from __future__ import annotations

import json
import re
from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult


SPEC = """# 功能规格：方块躲避

## 1. 概述
- **一句话定位**：移动方块躲避持续下落的障碍并争取高分。
- **目标玩家与平台**：PC 键盘玩家。
- **单局时长 / 会话形态**：1-3 分钟单局，可立即重开。
- **设计支柱（3 条以内）**：即时操作、清晰反馈、快速重开。

## 2. 核心循环
左右移动 → 躲开障碍 → 生存时间增加 → 障碍继续生成。

## 3. 操作与输入
| 输入 | PC | 移动端 | 效果 |
|---|---|---|---|
| 水平移动 | A/D 或方向键 | 本期不做 | 左右移动 |
| 重开 | R | 本期不做 | 结束后开始新一局 |

## 4. 用户故事与验收标准
### US1：移动与躲避（优先级 P1）
作为玩家，我希望左右移动，以便躲避障碍。
- **AC-1.1** Given 游戏进行中 When 按下水平移动键 Then 玩家以每秒 6 单位移动且不越过边界。

### US2：失败与重开（优先级 P1）
作为玩家，我希望碰撞后看到结果并重开，以便继续挑战。
- **AC-2.1** Given 游戏进行中 When 玩家碰到障碍 Then 游戏进入结束状态且分数停止增加。
- **AC-2.2** Given 游戏已结束 When 按下 R Then 状态和分数重置并开始新一局。

## 5. 游戏规则与状态
- 状态机：Ready → Playing → GameOver → Playing。
- 胜负/结束条件：碰到障碍即结束，无胜利条件。
- 计分规则：生存时间按秒向下取整。

## 6. 数值与配置
| 配置项 | 默认值 | 单位 | 说明 |
|---|---|---|---|
| 玩家速度 | 6 | 单位/秒 | 水平移动速度 |
| 水平边界 | 8 | 单位 | 玩家中心可到达的绝对坐标 |

## 7. 边界情况
同时按左右键时不移动；结束状态忽略移动输入；快速重开只触发一次重置。

## 8. 表现与反馈（占位资源）
使用基础 Cube；结束时用 IMGUI 显示分数和重开提示。

## 9. 非目标（本期不做）
移动端输入、音频、正式美术、联网排行榜。

## 10. 待确认问题
无。
"""

PLAN = """# 技术方案：方块躲避

## 1. 技术上下文
- Unity 2021.3+，内置渲染管线，旧版 Input Manager，IMGUI。
- 无第三方包；目标 60 FPS，同屏对象不超过 50。

## 2. 宪章符合性检查
规则由纯 C# 类维护，MonoBehaviour 只负责输入和表现；参数集中到配置；事件用于状态通知；
Update 中无查找和分配；移动乘 deltaTime；编辑器代码位于 Editor；提供一键场景菜单。

## 3. 目录结构
```text
Assets/BlockDodge/Scripts/Core/GameRules.cs
Assets/BlockDodge/Scripts/Gameplay/GameController.cs
Assets/BlockDodge/Scripts/Editor/DemoSceneBuilder.cs
Assets/BlockDodge/Tests/EditMode/GameRulesTests.cs
```

## 4. 模块与类设计
| 类 | 类型 | 文件路径 | 职责 | 关键公开 API |
|---|---|---|---|---|
| GameRules | 纯C# | Assets/BlockDodge/Scripts/Core/GameRules.cs | 状态与分数 | Start(), Tick(float), GameOver() |
| GameController | MonoBehaviour | Assets/BlockDodge/Scripts/Gameplay/GameController.cs | 输入与移动 | 无 |
| DemoSceneBuilder | Editor | Assets/BlockDodge/Scripts/Editor/DemoSceneBuilder.cs | 创建演示场景 | Build() |
| GameRulesTests | EditMode test | Assets/BlockDodge/Tests/EditMode/GameRulesTests.cs | 规则测试 | 测试方法 |

## 5. 数据与配置
原型通过 GameController 序列化字段保存 playerSpeed=6、horizontalLimit=8。

## 6. 运行时流程
Awake 创建规则 → Start 开局 → Update 输入与计时 → 碰撞结束 → R 重开。

## 7. 场景与预制体搭建
菜单 Game AI SDD/Build Block Dodge Demo 创建相机、玩家和控制器。

## 8. 测试策略
GameRulesTests 验证开始、计分、结束冻结和重开；在演示场景手工验证 AC-1.1、AC-2.1、AC-2.2。

## 9. 风险与取舍
使用 IMGUI 和基础方块，优先保证原型可运行。
"""

TASKS = {
    "tasks": [
        {
            "id": "T001",
            "title": "实现游戏规则状态机",
            "kind": "core",
            "story": "US2",
            "covers": ["AC-2.1", "AC-2.2"],
            "files": ["Assets/BlockDodge/Scripts/Core/GameRules.cs"],
            "depends_on": [],
            "parallel": False,
            "details": "实现 GameRules 的开始、计时、结束和重置 API。",
            "done_when": "规则状态和分数可由纯 C# 调用验证。",
            "status": "pending",
        },
        {
            "id": "T002",
            "title": "实现玩家控制器",
            "kind": "gameplay",
            "story": "US1",
            "covers": ["AC-1.1"],
            "files": ["Assets/BlockDodge/Scripts/Gameplay/GameController.cs"],
            "depends_on": ["T001"],
            "parallel": False,
            "details": "读取水平输入，按速度和边界移动，并驱动 GameRules。",
            "done_when": "玩家按输入移动且不越界。",
            "status": "pending",
        },
        {
            "id": "T003",
            "title": "创建一键演示场景工具",
            "kind": "editor",
            "story": "US2",
            "covers": [],
            "files": ["Assets/BlockDodge/Scripts/Editor/DemoSceneBuilder.cs"],
            "depends_on": ["T002"],
            "parallel": False,
            "details": "添加菜单命令并创建相机、玩家和控制器。",
            "done_when": "菜单命令可创建并保存可运行场景。",
            "status": "pending",
        },
        {
            "id": "T004",
            "title": "验证游戏规则",
            "kind": "test",
            "story": "US2",
            "covers": ["AC-2.1", "AC-2.2"],
            "files": ["Assets/BlockDodge/Tests/EditMode/GameRulesTests.cs"],
            "depends_on": ["T001"],
            "parallel": True,
            "details": "使用 NUnit 验证计时、结束冻结和重开。",
            "done_when": "EditMode 测试全部通过。",
            "status": "pending",
        },
    ]
}


class OfflineGameModel(BaseChatModel):
    """Return a small coherent Unity prototype without network access."""

    @property
    def _llm_type(self) -> str:
        return "offline-game-model"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        del stop, run_manager, kwargs
        prompt = "\n".join(str(message.content) for message in messages)
        text = self._response(prompt)
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=text))])

    def _response(self, prompt: str) -> str:
        if "questions" in prompt and "关键的歧义" in prompt:
            return '{"questions":[]}'
        if "passed" in prompt and "严格的游戏项目评审" in prompt:
            return '{"passed":true,"score":9,"issues":[],"feedback":""}'
        if '"findings"' in prompt and "跨文档一致性分析" in prompt:
            return '{"findings":[],"summary":"规格、方案和任务相互一致，可以开始实现。"}'
        if '"tasks"' in prompt and "拆成可以逐个交给 AI 编码" in prompt:
            return json.dumps(TASKS, ensure_ascii=False)
        if "功能规格（spec.md）" in prompt and "技术方案" in prompt:
            return PLAN
        if "游戏创意" in prompt and "功能规格" in prompt:
            return SPEC
        if "负责修复编译错误" in prompt:
            return self._existing_blocks(prompt)
        if "负责实现一个开发任务" in prompt:
            match = re.search(r'"id":\s*"(T\d+)"', prompt)
            return self._task_code(match.group(1) if match else "")
        return "{}"

    @staticmethod
    def _existing_blocks(prompt: str) -> str:
        current = prompt.rsplit("# 相关文件当前内容", 1)[-1]
        blocks = re.findall(
            r"(### FILE: .*?\n```[^\n]*\n.*?\n```)", current, re.S
        )
        return "\n\n".join(blocks)

    @staticmethod
    def _task_code(task_id: str) -> str:
        outputs = {
            "T001": """### FILE: Assets/BlockDodge/Scripts/Core/GameRules.cs
```csharp
namespace BlockDodge.Core
{
    public sealed class GameRules
    {
        public bool IsPlaying { get; private set; }
        public float ElapsedSeconds { get; private set; }
        public int Score => (int)ElapsedSeconds;
        public void Start() { ElapsedSeconds = 0f; IsPlaying = true; }
        public void Tick(float deltaTime) { if (IsPlaying && deltaTime > 0f) ElapsedSeconds += deltaTime; }
        public void GameOver() { IsPlaying = false; }
    }
}
```""",
            "T002": """### FILE: Assets/BlockDodge/Scripts/Gameplay/GameController.cs
```csharp
using BlockDodge.Core;
using UnityEngine;

namespace BlockDodge.Gameplay
{
    public sealed class GameController : MonoBehaviour
    {
        [SerializeField] private float _playerSpeed = 6f;
        [SerializeField] private float _horizontalLimit = 8f;
        private GameRules _rules;
        private void Awake() { _rules = new GameRules(); _rules.Start(); }
        private void Update()
        {
            if (!_rules.IsPlaying && Input.GetKeyDown(KeyCode.R)) _rules.Start();
            if (!_rules.IsPlaying) return;
            var x = Input.GetAxisRaw("Horizontal") * _playerSpeed * Time.deltaTime;
            var position = transform.position;
            position.x = Mathf.Clamp(position.x + x, -_horizontalLimit, _horizontalLimit);
            transform.position = position;
            _rules.Tick(Time.deltaTime);
        }
        private void OnCollisionEnter(Collision other) { _rules.GameOver(); }
        private void OnGUI() { GUI.Label(new Rect(10, 10, 240, 40), $"Score: {_rules.Score}"); }
    }
}
```""",
            "T003": """### FILE: Assets/BlockDodge/Scripts/Editor/DemoSceneBuilder.cs
```csharp
using BlockDodge.Gameplay;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace BlockDodge.Editor
{
    public static class DemoSceneBuilder
    {
        [MenuItem("Game AI SDD/Build Block Dodge Demo")]
        public static void Build()
        {
            var scene = EditorSceneManager.NewScene(NewSceneSetup.DefaultGameObjects);
            var player = GameObject.CreatePrimitive(PrimitiveType.Cube);
            player.name = "Player";
            player.AddComponent<GameController>();
            EditorSceneManager.SaveScene(scene, "Assets/BlockDodgeDemo.unity");
        }
    }
}
```""",
            "T004": """### FILE: Assets/BlockDodge/Tests/EditMode/GameRulesTests.cs
```csharp
using BlockDodge.Core;
using NUnit.Framework;

namespace BlockDodge.Tests
{
    public sealed class GameRulesTests
    {
        [Test]
        public void GameOverFreezesScore()
        {
            var rules = new GameRules();
            rules.Start();
            rules.Tick(1.5f);
            rules.GameOver();
            rules.Tick(1f);
            Assert.AreEqual(1, rules.Score);
        }
    }
}
```""",
        }
        return outputs.get(task_id, "")
