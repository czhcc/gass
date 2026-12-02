# 第六阶段修订验收准备结论

**BLOCKED。** 两个冻结空图窗口缺少合法运行输入及真实浏览器证据。修订执行契约和覆盖映射已形成，正式冻结及正式验收尚未开始。

| 实际缺口 | 独立准备复验结论 |
| --- | --- |
| 工作台四个单会话对账窗口 | 同一个真实 Chromium 会话重跑 4/4。银行历史收据 v0 观察后回到实时 v1。E2E-O 以实际运行终态游标为准等待原生续流，本次游标 3 至 140，137 帧与 DOM 及 SQLite 一致。S6-38 和 S6-27 unauthorized 也取得同窗对账。现有业务代码无需改动。 |
| 两个同基线设备分支 | 按有限裁决完成独立实证复核。每窗 80 条原始事件完整对 SQLite，29 条冻结关键事件各一次，14 条原自动匹配拒绝的附加事件各有归属。两个成对实跑补采隔离的活 lease 分配、清除，和无干预对照。保留父切点、来源、因果、权限及唯一业务效果。原自动拒绝保留。 |
| E2E-O、S6-38 四条恢复断言 | 4/4 取得独立证据。分别用不同的隔离执行，同一场景内部保持同一个真实浏览器和运行，跨两个实际 JVM 共用同一个 SQLite，原生 SSE 分别恢复 62、46 帧，原 Action 收据保持唯一，与各自无故障对照的 T3/v6 一致。 |
| S6-19 迟到 Action | 按原夹具实际重跑，构建日志与 Surefire XML 各出现唯一且相同标记。实际旧 lease 13 请求收到 `CancellationException`，同请求从 RUNNING 到 CANCELLED，状态仍为 v1，唯一原收据无变更。 |
| 两个空图窗口 | `s6-11-observed`、`s6-34-i18n-keyboard-and-errors` 保持强制、未验证。真实 API 可建空世界，但正式基线与当前实现均拒绝空可见域场景，也拒绝零 Agent 和清空被场景引用的世界。独立检索过合成 JSON 和已知隔离 SQLite，未找到带有效运行身份、真空图、T0/v0、无模型调用及无待办的历史资产。原独立输入没有明确要求现建实时运行，合法历史空运行可以满足输入，但仍须执行原浏览器断言。 |

只有在取得可信历史空运行，或负责人另行确认需要实现真实空图运行并在隔离环境验证后，才能重新判断准备是否充分。工作台已有 44/46 个原窗口的分组证据，本次四窗补验解决了此前单会话差异。其余工作台、设备原窗口、历史累计回归及所有 A/B 义务仍在正式候选验收时实际执行。这里的通过数指准备阶段针对具体缺口的复验。

三组独立 Reviewer 分别完成工作台/空图、两项跨重启恢复、设备分支和映射复核。覆盖复核确认 123 项 A、28 项 B、3 项原批准不适用，保留 358 条关联、65 个变体、448 条执行路径及全部原业务标准。可复算映射已完成。缺失空图两条证据阻止给出 `READY_FOR_REVISED_ACCEPTANCE_FREEZE`。

## 工程验证与真实门禁

使用准备业务代码 `e1d27b573bca2433759ffc185fa40a6e33bfda62` 的原始 Git 源码和原夹具，后端完整 Maven package 216 项通过，其中包括独立迟到 Action。前端 94 项通过。生产构建第一次因本地已有 dist 目录权限失败，改用独立空输出目录后通过。已登记可信门禁测试 111 项通过。

`e9a3680654a4a1047df1c53a128087da859ef68d` 恢复了分支上已登记可信版本 `765aab0c495d0f27be3e922d81f5ab8e9d3af625` 的精确受保护原字节。同仓外实际批准核对 18/18，业务源码及原夹具与上述准备业务提交一致。未登记的 `f8ac9272541f02c22723c261842bef182a02de40` 保留原 Git 历史和摘要，按独立副本用于辅助采集。实际独立导出的原 Stage Gate 为 `BLOCKED`，退出码 `2`，`nextStageAllowed=false`，原因为缺少未冻结的正式 `check-manifest.json`。拟采用的 A/B 准入是另行明确批准并冻结的本阶段执行方式，原报告原样保留。

[执行映射](revised-acceptance.draft.json) · [协议及审批摘要](revised-acceptance.bundle.sha256) · [原始证据索引](evidence/revised-execution/index.json) · [工作台独立审查](evidence/revised-execution/workbench/review.md) · [设备及覆盖独立审查](evidence/revised-execution/device/review.md) · [恢复独立审查](evidence/revised-execution/recovery/review.md) · [原 Stage Gate 报告](evidence/revised-execution/gate/original-after-registered-tools-restoration.json)
