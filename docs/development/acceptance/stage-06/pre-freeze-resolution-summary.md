# 第六阶段开工阻塞专项建设总结

专项建设完成。项目负责人依据第三次独立验证批准将 `efa1ae32c09978991cdfe97b0434555fc0e2aee1` 登记为第六阶段可信门禁基础设施。两份真实隔离 CLI 正例均退出 0，`nextStageAllowed=false`。6A 处于开工准备阶段。 [独立验证](pre-freeze-resolution-review-03/review.md) · [可信版本和 18 个受保护 Git blob SHA-256](trusted-infrastructure.json)

## 原始阻塞与两层冻结

此前的冻结流程要求在 6A 开工前提供完整的物理执行定义，但部分命令参数、夹具摘要、文件、断言定位和 DOM 选择器依赖 6A～6C 的实际实现。旧版产品观测还难以表达真实登录、同文档场景窗口、动态运行 ID、跨层取点与历史只读证据。原批准针对这两个阻塞开展专项建设。 [原方案](pre-freeze-resolution.md) · [实施批准](pre-freeze-resolution-approval.json)

| 环节 | 职责及保护 |
| --- | --- |
| 开工前第一层 | 负责人先批准并冻结 `business-contract.json`。固定基线、指南、可信工具、范围、检查和关联、适用条件、场景语义、证据要求、预算和自动准入。门禁以独立提供的批准记录核对实际时间、Git 提交和摘要。 |
| 随实施落实 | 物理命令、路径、断言定位和证据字段只能在第一层批准的范围内补齐。独立 Reviewer 审核每批绑定并保存记录。变更既定标准、范围或预算须另行批准。 |
| 正式候选前第二层 | 负责人批准已完整绑定的草案，冻结 `check-manifest.json` 与 SHA-256。门禁逐项验证第一层投影、绑定审查及冻结顺序，候选形成后单独登记。 |

两份指南升级为 V3.1，AGENTS.md 同步区分开工授权、执行绑定审查及最终验收。历史指南和阶段 1～5 冻结资料沿用各自版本。阶段 6 草案逐项核对保留 154 项检查、358 条原验证关联、65 个场景变体、151 项最低覆盖。第三轮验证逐一删除 151 个必保项，均被门禁拒绝。 [AGENTS.md](../../../../AGENTS.md) · [开发实施指南](../../../GASS_AI开发实施指南.md) · [独立验收指南](../../../GASS_AI独立验收指南.md) · [独立覆盖审计](../../review/stage-06-pre-freeze/closeout/round-03/input-audit.json)

## 真实产品观测及缺陷关闭

采集器在受管同源代理启动真实 GASS 服务、Chrome 工作台和隔离 JVM。通过会话摘要、转发标识、运行 ID、执行窗口及 Chrome CDP 绑定 HTTP 和 SSE。DOM 时间线与独立持久快照对账，检查状态、事件去重和顺序。SQLite 由两个先后运行的 JVM 打开，故障回滚后的重试和幂等重放最终仅留下一个有效 Action 收据。原有业务代码、测试、迁移及运行配置与原基线一致。 [实施报告](pre-freeze-resolution-implementation.md) · [真实运行摘要](../../review/stage-06-pre-freeze/closeout/round-03/independent-runtime-summary.json)

| 轮次 | 候选 | 实测结论与关闭依据 |
| --- | --- | --- |
| 1 | `82ac18503f4df0e7beedb76808ed97e727684538` | FAILED。S6-PREFREEZE-001 允许同一取点 REST 版本或时间冲突。S6-PREFREEZE-002 允许互换正常连接的两条实际到达 ordinal。S6-34 历史请求清册未证明真实 POST 可被发现。 |
| 2 | `8f647d8bc9c91030c47b0c6b8add08f3d87a8dcc` | FAILED。001 通过独立同取点 REST/SQLite 读取和真实时钟事件链关闭。S6-34 通过浏览器清册对账、运行指纹与真实 POST/405 反例关闭。002 仍允许缺失代理断开证明及其与旧游标的组合。 |
| 3 | `efa1ae32c09978991cdfe97b0434555fc0e2aee1` | PASSED。002 原样反例全部拒绝，受保护观察器将客户端断开及检查点、CDP 终止、同连接代理证明与恢复请求绑定。真实精确重连和获准的较早游标重放均通过。001 和 S6-34 保持关闭。 |

历史只读比对覆盖整个历史窗口的浏览器业务请求和代理清册，包括失败写请求。独立状态和 SQLite 前后指纹保留状态版本、事件位置、队列、收据、模型及外部查询计数。实际逻辑时钟正例保持图谱版本 0，模拟时间从 0 到 11，推进由真实、连续的持久事件证明。SSE 正例和乱序注入使用不同设置，恢复检查根据获批策略验证游标，并与最终持久事件末端及 DOM 对账。 [首轮](pre-freeze-resolution-review/review.md) · [第二轮](pre-freeze-resolution-review-02/review.md) · [第三轮](pre-freeze-resolution-review-03/review.md) · [原始证据归档](../../review/stage-06-pre-freeze/closeout/README.md)

## 回归及版本登记

第三轮独立运行通过 95 项门禁测试、原七个基础设施反例、七个补充连接归属与完整性反例、175 项后端测试、86 项前端测试、生产构建、格式及架构检查。阶段 1～5 回放 11 份门禁记录，运行 23 份原历史独立 Java 夹具中的 59 个方法，完成两侧各 9 项浏览器检查和各 16 个 HTTP 查询观察，三个历史运行同库重开无差异，并发只提交一次。 [回归索引](pre-freeze-resolution-review-03/evidence-index.json)

证据契约继续使用 v2，真实产品观测配置为 `gass-workbench-v2`。可信登记固定受保护文件原始 Git blob 的 SHA-256，保留此前可信版本 `46b1164adda4b4a7b81ee2bb966fd212e13ab9bc` 和基线 `e5f717dd6725715609748ae30c9f5a715531c103` 的独立记录。新正式基线以实际合并后的 `main` 为拟登记值，须核对可信候选为祖先、18 个文件逐字节一致及两份指南摘要。 [可信登记](trusted-infrastructure.json) · [原 V3.0 基线](baseline.json)

合并后的集成复跑通过后端 175 项、前端 86 项、门禁 95 项、Spotless、生产构建及编译架构检查。11 份历史门禁结论和 19 套独立 Java 夹具的 59 个方法复验一致。真实 GASS 浏览器和双 JVM 同库恢复的隔离 CLI 正例退出 0，`nextStageAllowed=false`，本次走受管主动断开的三个原样回归 CLI 均拒绝。 [集成验证结果](../../review/stage-06-pre-freeze/closeout/integration-results.json) · [隔离 CLI](../../review/stage-06-pre-freeze/closeout/integration-product-cli.json)

## 剩余开工条件及维护边界

- 正式登记合并后的基线并准备第一层业务契约，完成能在基线上落实的历史、架构和门禁绑定。
- 负责人分别决定真实 LLM 和真实业务 MCP 的适用性、安全配置及预算，批准第一层冻结和 6A 开工。第二层在 6A～6C 完成且执行定义齐备后另行审批。
- 真实验证覆盖已批准的 GASS 工作台及隔离环境。业务服务联调、正式阶段 6 候选和真实预算未进行验证。重跑需重新生成隔离会话及数据库，保留已归档的输入、断言、观测和实际日志身份。
- 本轮结束后按正式阶段流程维护。受保护工具发生变化须独立验证，并重新登记可信版本和全套摘要。运行观测仍需按相同归属、窗口和持久证据核对。
