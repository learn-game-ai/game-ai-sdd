---
name: cmd-test
description: 执行 TDD 工作流——编写失败的测试用例、实现测试用例、验证测试用例。对于 bug，使用 Prove-It 模式。
---

调用 `skills/test-driven-development` 技能。

新增功能：
1. 编写能够描述预期行为的测试（测试结果应该失败）。
2. 实现代码，使测试通过
3. 在保持测试通过的前提下重构

对于缺陷修复（Prove-It 模式）：
1. 编写能够复现缺陷的测试（必须失败）
2. 确认测试失败
3. 实现修复
4. 确认测试通过
5. 运行完整的回归测试套件

对于浏览器相关问题，还需调用 `skills/browser-testing-with-devtools`，通过 Chrome DevTools MCP 进行验证。
