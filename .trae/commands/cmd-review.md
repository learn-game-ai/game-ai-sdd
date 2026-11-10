---
name: cmd-review
description: 从五个维度开展代码审查——正确性、可读性、架构、安全性和性能
---

调用 `skills/code-review-and-quality` 技能。

从以下五个维度审查当前变更（已暂存的变更或最近的提交）：

1. **正确性**——是否符合规格？是否处理了边界情况？测试是否充分？
2. **可读性**——命名是否清晰？逻辑是否直接？组织是否合理？
3. **架构**——是否遵循现有模式？边界是否清晰？抽象层次是否恰当？
4. **安全性**——是否验证了输入？密钥是否安全？是否检查了认证与授权？（使用 `skills/security-and-hardening` 技能）
5. **性能**——是否避免了 N+1 查询？是否存在无界操作？（使用 `skills/performance-optimization` 技能）

将发现的问题分为 Critical、 Required、 Optional 或 Nit。
输出结构化审查报告，并提供具体的 file:line 引用和修复建议。
