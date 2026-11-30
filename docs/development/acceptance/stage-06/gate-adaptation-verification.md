# 第六阶段门禁适配独立验证

**状态为待独立验证。** 独立验收会话、执行时间、独立报告及结论由项目负责人安排后登记。

- 门禁基础设施候选完整 Git SHA 为 `52b55444f9ae9874614b3f9d710200a2c764b85b`。
- 审查分支为 `docs/stage-06-gate-adaptation-plan`。候选之后的登记提交补充候选坐标。受保护文件的候选 SHA-256 见证据索引的 `testedToolFiles`。

批准范围和依据见 [批准记录](gate-adaptation-approval.json) 和 [方案 1.1](gate-adaptation-plan.md)。实施方实测记录见 [实施报告](gate-adaptation-report.md) 和 [开发自测证据索引](gate-adaptation-evidence-index.json)。

独立验收应从登记的候选完整 Git SHA 取得工具和受保护文件摘要，重新运行方案 §6 的矩阵，另存独立输出。重点复核前五阶段冻结字节与原门禁兼容、阶段6必验及关闭缺陷覆盖、证据版本绑定、真实浏览器和 JVM 样例、以及样例报告的准入隔离。请记录执行命令、退出码、独立会话身份和原始证据，并逐项给出结论。
