# 第六阶段设备关键事件匹配专项独立验证

**技术候选通过定向独立验证。第一层冻结仍受多运行设备前态采集阻塞。** 独立 Reviewer 会话 `stage06-device-events-20261201-independent-reviewer` 于 `2026-12-01T15:22:15.757109+08:00` 完成固定候选及草案核验。候选为 `879110c4ca9a4dab42dafd6a69b7b53cf279e378`，对照准备提交为 `5226e8447ca16e3a1b21a275b10ea3c0ad06e95c`。草案 SHA-256 为 `53cd7791f3bb84510b9ea5ee86535b399cd735abdbfd0943269541c40fe621cc`。 [拟可信工具及 Git blob 摘要](device-events-baseline-proposal.json)

## 已验证

- 独立导出可信候选 Git blob，在隔离副本运行全部门禁测试。100 项通过，包含原 95 项及 5 项新增定向测试。额外 4 个独立正例通过，25 个反例拒绝，覆盖辅助审计、缺失、重复、乱序、时点、因果、禁止或未登记事件、跨运行、原始事件不全和非法匹配模式。
- 真实 Chrome 和 GASS 隔离 CLI 正例验证设备从 T0/v0 到 T0/v1。完整事件为 6 条，原始 `/events` JSON 与独立 SQLite 摘要一致。3 项检查、2 条命令、14 项证据，退出 0，`nextStageAllowed=false`。篡改 SQLite 对账摘要、裁剪状态报告、尝试正式入口及不匹配的独立批准四个反例均退出 1。
- 原精确设备模式另通过完整旧隔离 CLI，7 项检查、5 条命令、40 项证据，退出 0 且 `nextStageAllowed=false`。通用 `projection()` 精确语义、阶段 1～5 校验及两层冻结白名单保持。第一层保护另有 2 个允许场景通过和 164 个反例拒绝，包括逐个删除 151 个最低项、改事件语义和跳过批准或审查。
- 12 项使用按首层约束核验的关键事件匹配。原两项银行一分转账与静态回放仍精确匹配。154 项检查及原标准、358 条验证关联、65 个场景变体、151 项适用、3 项不适用及 448 个物理绑定全部保留。

[原始证据索引](device-events-evidence/index.json) · [专项 CLI](device-events-evidence/cli-positive.json) · [完整设备事件原件](device-events-evidence/stage6-device-e2e/cycle-1/state.json) · [原精确设备 CLI](device-events-evidence/legacy-exact-cli-positive.json)

## 冻结阻塞

现有隔离正例使用单个预置的 `information-demo` 运行，其前后态均可由受保护观察器取得。正式设备定义在一个受管周期内包含多个独立设备、排名、银行及回放运行。采集器仅为 `information-demo` 设置初始运行 ID。当前正式定义使用空 seed，因此首窗 `before=null`。后续窗口的前态采集来自上一窗口的运行，换到独立运行时与该场景后态不匹配。

此问题在新匹配器之前触发。设备门禁仍要求前态是成功的读取，并与后态地址和运行身份一致。seed、独立窗口定义及前态采集属于受保护定义，现有物理绑定无法补齐。当前专项不包含部署或正式业务开发，也未修改该采集路径。需由负责人决定如何取得每个真实设备场景的独立同运行前态，随后再批准首层冻结和 6A 开工。技术候选通过的结论保持。 [绑定计划](execution-binding.md) · [最终审批材料](owner-decisions.md)
