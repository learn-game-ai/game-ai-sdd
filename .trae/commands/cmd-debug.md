---
name: cmd-debug
description: 使用抖音虚拟资产调试器开展单机、SharedMode 或 DedicatedServer 调试，分析日志、定位问题，并按任务范围修复和回归。
---

# 平台调试

使用 [hamlet-debugging](../skills/hamlet-debugging/SKILL.md)，按[模拟器调试说明书](../skills/hamlet-debugging/references/simulator-debugging-manual.md)执行。

从用户描述和当前工程确定场景、网络模式、参与玩家、复现步骤与预期结果；已有信息直接沿用。未指定模式时先检查项目配置。

用法示例：

- `/cmd-debug 单机调试，检查场景加载和交互`
- `/cmd-debug SharedMode，两个仔仔进入同一房间，定位物体位置不同步`
- `/cmd-debug DedicatedServer，两客户端和一个服务端，修复重复结算并回归`
- `/cmd-debug 分析已有日志，定位第二个玩家进房失败的原因`

输出复现结果、关键日志与源码依据、根因、修复内容和原场景回归结果。只分析的任务输出诊断；修复任务继续完成验证。
