# GASS Stage 7 第一次正式独立验收补充报告

**正式独立验收结论为 FAILED。暂不建议负责人批准准入。** 已确认一项重大产品缺陷 STAGE07-001。撤权后，独立「业务目标与评价」面板可继续显示，或在真实旧响应迟到后重新显示，包含已撤权对象贡献的聚合指标。该缺陷影响 G-09 与 S7-23。

| 项目 | 本轮结果 |
| --- | --- |
| 38项适用必验 | 35通过、2失败、1阻塞 |
| 6项7C条件检查 | 6项原批准不适用 |
| 154项历史累计检查 | 151项适用全部通过、3项原批准不适用 |
| 358条历史关联 | 355条适用全部通过、3条不适用 |
| 65个冻结变体 | 65个全部通过 |
| Stage 6.1的27项 | 26项通过。S61-G03与S7-25共用本轮负责人签认，仍待确认 |

- 正式候选 `5ddf92432a1ea10c2128a144bdf614084f45d123`
- 正式开发基线 `32ef4959c30c60f8c7fc75f493572ea2f32b118e`
- 冻结清单 SHA-256 `8d849f0be40b3494882c8595958d33d44ccee6d76f75b0fc83b1772700199d37`

独立检出仍是指定候选，Git 工作树干净。冻结提交与候选中的清单摘要一致。首轮报告和2,144份列入原索引的材料逐份复核原始 SHA-256，全部匹配。继续使用同候选、同标准且仍适用的首轮工程结果，包括后端238项、前端129项、历史原样110项、类型化证明36项，以及原 Spotless、架构、锁定安装和生产构建。 [候选和冻结核对](target/candidate-integrity-final.json) · [原始材料完整性](target/first-attempt-preservation.json) · [首轮报告](../review.md)

## 重大缺陷 STAGE07-001

使用原设备世界和两个由产品实际冻结的授权域计数指标。独立 Chromium 打开历史观察 T1/v3 #54。正常有权时，实际评价面板显示授权设备数3、授权待机设备数1。重新打开面板时，驱动保存真实 HTTP 200 的原响应字节，并在浏览器应用层延迟交付。

通过真实请求撤销 s6-master 对备用设备的授权。SQLite 持久化记录与该 Chromium 收到的 SSE #70 匹配。重新请求同一历史坐标后，服务端指标为2和0。实际旧响应交付后，浏览器上的独立评价面板显示3和1，来自旧授权范围的派生值重现。浏览器取证命令退出0表示三段观测执行完整，产品断言为 FAILED。 [失败原始断言](target/evaluation-panel-defect-assertions.json) · [原始旧响应](target/browser-business-evaluation-panel/01-open-panel-and-capture-native-old.json) · [撤权前后服务观测](target/browser-business-evaluation-panel/02-revoke-and-record-current-panel.json) · [失败 DOM](target/browser-business-evaluation-panel/03-deliver-real-metric-body.json) · [失败截图](target/browser-business-evaluation-panel/03-deliver-real-metric-body.png) · [SQLite 和 SSE](target/evaluation-panel-defect-sqlite.json)

在另一独立运行的正常请求对照中，已打开的评价面板在撤权后同样保留3和1。关闭并重开面板后，合法的2和0正常显示。独立评价面板的读取只监听运行、事件序号和图谱版本。工作台中的业务报告同时获得权限变更版本。 [普通撤权对照](target/browser-business-evaluation-normal-stable/02-revoke-without-delay-or-interception.json) · [重新打开正例](target/browser-business-evaluation-normal-stable/03-positive-reopen-after-revocation.json) · [源码观察](target/evaluation-panel-source-observation.json)

业务报告、报告内计数、方案比较和图谱证据均完成真实迟到响应对照。报告保持2和0。方案比较中的被撤权支保持2和0，兄弟支保持3和1。失效图谱证据未恢复。授权校验、坐标和兄弟分支隔离的正对照见相应记录。 [报告对照](target/browser-report-actual-delivery/judgements.json) · [报告数值](target/browser-scope-metrics-delivery/03-deliver-actual-prior-response-and-recheck.json) · [方案比较迟到对照](target/browser-late-comparison/03-release-real-comparison-and-verify.json) · [图谱证据迟到对照](target/browser-graph-evidence-delay/revoke-after-old-delivery.json)

## 原阻塞关闭情况

- **G-11 通过。** 重跑16个原冻结窗口，补齐13项历史累计检查、13条历史浏览器关联及4个冻结变体。原浏览器业务命令全部实际退出0。6个旧辅助包装器拒绝带实际运行参数的 Studio 路由。本轮从保留原始输出逐一核对同一 Chromium 的文档与运行边界、真实 HTTP/SSE、截图、业务见证及 SQLite。工具包装退出码原样保留。 [逐窗口对账](target/original-windows-reconciliation.json) · [完整累计明细](cumulative-regression-coverage.json)
- **S61-B05 通过。** 同一页面完成 T0/v1 与 T1/v3 证据切换、证据子图、恢复全图及返回实时。在真实 SSE 更新中保留历史 #6 的选择，浏览步骤前后无新增业务事件。 [跨版本与 SSE](target/stage61-history-two-versions/version-observe-while-live-event.json) · [恢复全图及实时](target/stage61-history-two-versions/version-full-and-return.json)
- **S61-R03 通过。** 历史映射中的适用关联和冻结变体全部获得证据。保留首轮的110项历史原样、36项类型化证明及迟到 Action。 [累计明细](cumulative-regression-coverage.json)
- **S7-23 失败。** 首轮缺失的同页面真实迟到交付证据已补齐，确认 STAGE07-001。G-09 对派生值的权限要求也被同一缺陷违反。 [缺陷清单](defects.json)
- **S7-25 待确认。** 四景的1440×900、1920×1080实际截图、运行入口、自然语言目标及方案验证操作记录均保留。受影响的 S61-G03 由同一负责人签认决定。 [负责人材料索引](owner-confirmation-index.json) · [实际操作说明](../owner-confirmation/README.md)

## 38项必验及6项条件检查

| ID | 首轮 | 更新结果 | 依据 |
| --- | --- | --- | --- |
| G-01 | PASSED | PASSED | 同候选正式证据已核验 |
| G-02 | PASSED | PASSED | 同候选正式证据已核验 |
| G-03 | PASSED | PASSED | 同候选正式证据已核验 |
| G-04 | PASSED | PASSED | 同候选正式证据已核验 |
| G-05 | PASSED | PASSED | 同候选正式证据已核验 |
| G-06 | PASSED | PASSED | 同候选正式证据已核验 |
| G-07 | PASSED | PASSED | 同候选正式证据已核验 |
| G-08 | PASSED | PASSED | 同候选正式证据已核验 |
| G-09 | PASSED | FAILED | STAGE07-001 |
| G-10 | PASSED | PASSED | 同候选正式证据已核验 |
| G-11 | BLOCKED | PASSED | 历史冻结窗口实测补齐 |
| G-12 | PASSED | PASSED | 同候选正式证据已核验 |
| G-13 | PASSED | PASSED | 同候选正式证据已核验 |
| S7-01 | PASSED | PASSED | 同候选正式证据已核验 |
| S7-02 | PASSED | PASSED | 同候选正式证据已核验 |
| S7-03 | PASSED | PASSED | 同候选正式证据已核验 |
| S7-04 | PASSED | PASSED | 同候选正式证据已核验 |
| S7-05 | PASSED | PASSED | 同候选正式证据已核验 |
| S7-06 | PASSED | PASSED | 同候选正式证据已核验 |
| S7-07 | PASSED | PASSED | 同候选正式证据已核验 |
| S7-08 | PASSED | PASSED | 同候选正式证据已核验 |
| S7-09 | PASSED | PASSED | 同候选正式证据已核验 |
| S7-10 | PASSED | PASSED | 同候选正式证据已核验 |
| S7-11 | PASSED | PASSED | 同候选正式证据已核验 |
| S7-12 | PASSED | PASSED | 同候选正式证据已核验 |
| S7-13 | PASSED | PASSED | 同候选正式证据已核验 |
| S7-14 | PASSED | PASSED | 同候选正式证据已核验 |
| S7-15 | PASSED | PASSED | 同候选正式证据已核验 |
| S7-16 | PASSED | PASSED | 同候选正式证据已核验 |
| S7-17 | PASSED | PASSED | 同候选正式证据已核验 |
| S7-18 | PASSED | PASSED | 同候选正式证据已核验 |
| S7-19 | PASSED | PASSED | 同候选正式证据已核验 |
| S7-20 | PASSED | PASSED | 同候选正式证据已核验 |
| S7-21 | PASSED | PASSED | 同候选正式证据已核验 |
| S7-22 | PASSED | PASSED | 同候选正式证据已核验 |
| S7-23 | BLOCKED | FAILED | STAGE07-001 |
| S7-24 | PASSED | PASSED | 同候选正式证据已核验 |
| S7-25 | BLOCKED | BLOCKED | 负责人待签认 |
| S7-C01 | NOT_APPLICABLE | NOT_APPLICABLE | 沿用原批准 |
| S7-C02 | NOT_APPLICABLE | NOT_APPLICABLE | 沿用原批准 |
| S7-C03 | NOT_APPLICABLE | NOT_APPLICABLE | 沿用原批准 |
| S7-C04 | NOT_APPLICABLE | NOT_APPLICABLE | 沿用原批准 |
| S7-C05 | NOT_APPLICABLE | NOT_APPLICABLE | 沿用原批准 |
| S7-C06 | NOT_APPLICABLE | NOT_APPLICABLE | 沿用原批准 |

正式准入由负责人另行决定。开放重大缺陷未关闭。第六阶段原自动 Gate 历史结果仍为 BLOCKED、退出码2、nextStageAllowed=false。候选、测试、冻结标准及历史验收原件保留。 [逐项结果](result.json) · [原阻塞关闭记录](original-blocker-closure.json) · [新增证据索引](evidence-index.json)
