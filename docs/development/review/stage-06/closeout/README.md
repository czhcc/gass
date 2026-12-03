# GASS 第六阶段结项

**第六阶段正式独立验收 PASSED，负责人准入 APPROVED。** 第一次正式独立验收为 BLOCKED。同一候选完成第一次验收的补充执行，36 项阻塞全部关闭，无开放重大缺陷。原自动 Stage Gate 的独立历史结论为 BLOCKED，实际退出码 2，`nextStageAllowed=false`。最终准入依据是已批准的修订 A/B 验收机制及负责人本次决定。第七阶段待另行授权。

| 版本 | 提交或摘要 |
| --- | --- |
| 正式候选 | `42d4ac9218f1a16a832adc460f6266c5cb8c93b9` |
| 正式业务基线 | `5f516fb155353dcd02ff1ec3d6d8c4fca97e3f11` |
| 第一层原冻结与契约 SHA-256 | `78c45813ef1f356bf915c3d1df851342fb5952f0` · `0005ce0841a1203755946da300cc2b2e3a014c09b54c2ed39dc8c0eee51dfcc4` |
| 修订第二层冻结与契约 SHA-256 | `63a575bb015af80134cb2979f6bd3532823adbe1` · `a1e7bf08177fa11bebfa509f3093156706b54336130aeae468d326741edc8ba3` |
| 已登记可信门禁 | `765aab0c495d0f27be3e922d81f5ab8e9d3af625`，18 个保护文件 |
| 独立辅助取证 | `f8ac9272541f02c22723c261842bef182a02de40`，按其登记摘要核对 |

[第一层原契约](../../../acceptance/stage-06/business-contract.json) · [修订冻结及有限修订](../../../acceptance/stage-06/revised-acceptance-freeze.json) · [可信工具迁移](../../../acceptance/stage-06/finalization/trusted-migration.registration-03.json) · [候选登记](../../../acceptance/stage-06/candidate.json)

## 建设成果

- **6A 事件驱动任务智能体。** 任务从事件和冻结触发规则产生，按运行和分支记录持久请求、领取租约、授权和业务收据。覆盖审批决定、撤销、预算、已超时或已回收租约的迟到 Action 拒绝，以及 JVM 重启后的恢复和幂等。 [6A 实施报告](../../../acceptance/stage-06/6a/implementation.md)
- **6B 可视化推演工作台。** 将实时事件、关系、任务与来源、审批和状态变化汇入可视化工作台，支持回放、历史只读、运行切换和断线续读。真实浏览器覆盖同源 HTTP/SSE、数据对账、DOM、键盘操作、中英标签及错误反馈，包括两个 T0/v0 空图窗口。 [6B 实施报告](../../../acceptance/stage-06/6b/implementation.md)
- **6C 综合业务推演闭环。** 对设备干预与未干预路径、同切点分支、泄密排名及范围证明，贯穿事件、任务、Action、规则、目标评价和最终图谱。真实 Chrome 跨两个 JVM 的重连恢复核对同一 SQLite、同一运行、持久事件尾、最终版本和业务效果唯一性。 [6C 实施报告](../../../acceptance/stage-06/6c/implementation.md)

## 验收与归档

| 正式范围 | 结果 |
| --- | --- |
| 全部检查 | 151 PASSED，0 FAILED，0 BLOCKED，3 NOT_APPLICABLE |
| A 类 | 123/123 通过 |
| B 类 | 28/28 通过 |
| 原验证关联 | 358 条，355 通过，3 条按原批准不适用 |
| 冻结场景变体 | 65/65 通过 |

首轮 115 项通过结果在同候选、同契约和原始证据摘要核对后保留。补充执行关闭 1 项独立执行环境问题、10 项验收辅助工具兼容问题及 25 项原始证据不足。关键依据为冻结锁文件离线安装与完整性证明、历史 JVM/HTTP 轨迹对账、真实浏览器逐窗观测与持久状态复核。覆盖 46 个工作台窗口和 14 个设备窗口，其中 58 窗本轮补采，两个独立空图窗口复用首轮同候选证据。 [首轮报告](../../../acceptance/stage-06/attempt-01/review.md) · [补充报告](../../../acceptance/stage-06/attempt-01/supplement-01/review.md) · [36 项逐条裁决](../../../acceptance/stage-06/attempt-01/supplement-01/blocked-check-dispositions.json) · [原自动门禁](../../../acceptance/stage-06/attempt-01/original-stage-gate-report.json)

首轮 593 份、补充 1,333 份原始证据均逐份重算 SHA-256，私有 ZIP 内的 1,926 份条目又逐份读回核对。原报告、逐项结果、索引、原门禁报告和补充裁决按原字节入库。原始数据库、服务日志及其它大体积或受限证据保存在本机专用私有归档，路径、包摘要和归档成员逐项列在索引中。仓外独立准入记录与仓库副本同字节。 [归档索引](archive-index.json) · [验收摘要](final-acceptance-summary.json) · [负责人准入](owner-admission.json)

## 适用边界与过程经验

- 原批准的 S5-C01、S6-C01、S6-C02 不适用。完成了确定性模型、AgentScope SDK 本地协议和本地 MCP 验证。真实外部 LLM 和业务 MCP 联调未纳入强制准入，实际模型、权限、凭证和费用预算仍需按后续联调任务单独决定。
- 自动门禁在版本绑定、证据完整性、原命令结果和可重复断言方面有价值。本阶段一度要求它同时判断实际浏览器边界、动态 SSE 时序、历史产品接口差异和跨 JVM 业务因果，工具研发与执行绑定的成本过高，也把部分取证环境问题变成了验收阻塞。首轮 36 项中 35 项源于工具兼容或证据不足，补充执行使用同一业务候选完成闭合。
- 下一阶段流程修订可据此区分启动前应冻结的业务预期和逐步完善的执行绑定。保留自动化对版本、来源、统计和可重复检查的验证，由独立 Reviewer 对实际业务语义和原始证据作出逐项判断。第七阶段的治理规则另行审批。

## 合并后回归

`main` 快进合并结项提交 `151dd5e41995d2de94bae71ccfd180d05b09111b`。后端、前端、工程脚本、独立夹具及指南均与正式候选逐 Git 树或文件字节核对一致。

- 常规后端 217 项全部通过。用冻结 Git 原字节加入迟到 Action 夹具后，完整后端通过 218 项。两份 Surefire 清册唯一新增的方法是 `ReviewerStage6LateProposalTest.oldSdkGatewayReceivesAndRejectsTheLateProposal`。
- 前端 18 套件共 97 项、生产构建、四个 Maven 模块的 Spotless、基于新构建产物的架构检查，以及 111 项门禁回归均通过。
- 历史原样夹具 110 项通过。第一次历史验证缺少浏览器与构建产物绑定，36 项类型化证明中 33 项通过。以本次构建的前端和真实 Chrome 重跑原夹具后，36 项全部通过。 [集成回归和证据索引](integration-results.json)

最终发布版本以 [GitHub main](https://github.com/czhcc/gass/tree/main) 为准。远端引用核验回执与原始回归证据一同保存在私有归档。
