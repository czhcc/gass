# 第六阶段 6A 实施检查点

实施提交 `3aa430a1278eef48f2f28f318a5819796c423de9`。正式业务基线为 `5f516fb155353dcd02ff1ec3d6d8c4fca97e3f11`，可信门禁为 `6e35ba3cbbf98395efb6d10c3029e453784a04fd`。第一层冻结提交为 `78c45813ef1f356bf915c3d1df851342fb5952f0`，SHA-256 为 `0005ce0841a1203755946da300cc2b2e3a014c09b54c2ed39dc8c0eee51dfcc4`。6A 开工时间为 2026-12-01T15:56:18+08:00。 [第一层契约](../business-contract.json) · [正式基线](../baseline.json)

## 实施

- 规则草稿、发布和冻结支持 `REQUEST_AGENT`。允许范围及 Action 显式取交集，运行冻结时核对 Master、Worker、规则修订和外部候选白名单。旧 Action 规则保持原响应及序列化格式。 [TriggerRuleCatalog.java](../../../../../backend/app/src/main/java/com/trs/simulation/rule/TriggerRuleCatalog.java)
- V16 保存研判请求、入队序号、原始事件坐标、失败次数、逻辑时点、输入版本、覆盖修订、持久 lease 及关联轮次。规则匹配、研判入队、源事件确认共用调度事务。合并只接受同运行、同规则修订、同权限和目标及同逻辑窗口的未领取请求。调度按到期时间、优先级和入队顺序进行。 [V16 迁移](../../../../../backend/bootstart/src/main/resources/db/migration/V16__agent_reasoning_request.sql) · [ReasoningRequests.java](../../../../../backend/app/src/main/java/com/trs/simulation/runtime/ReasoningRequests.java)
- 领取与轮次检查点先持久化。Master 和 Worker 通过现有 AgentScope 执行，模型及外部 Provider I/O 在写事务外。授权、覆盖修订、请求 lease 和 Action 期望版本在相应的服务端边界重验。Action 成功时仍原子提交图谱、事件和收据。恢复时继续原请求并复用已提交效果。 [RunService.java](../../../../../backend/app/src/main/java/com/trs/simulation/runtime/RunService.java) · [ActionCommitService.java](../../../../../backend/app/src/main/java/com/trs/simulation/runtime/ActionCommitService.java)
- 暂停和重启使旧 lease 失效。用户终止后取消未完成请求。外部候选审批等待、批准、拒绝和过期可审计，导入沿用只读来源约束和既有图谱提交。历史分支按所选序号继承当时可见的待办与事件引用，恢复产生新的执行 lease。 [KnowledgeExpansionService.java](../../../../../backend/app/src/main/java/com/trs/simulation/runtime/KnowledgeExpansionService.java) · [HistoryService.java](../../../../../backend/app/src/main/java/com/trs/simulation/history/HistoryService.java)
- 选中启用研判规则的运行冻结专项预算。运行读取通过 `GET /api/runs/{id}/reasoning-requests` 返回请求状态、因果引用、轮次、版本、尝试次数和任务关联。研判请求结束仍独立于全局目标证明、CEL 业务结果及推演终止。拥有未处理研判的运行继续受原冻结终止政策约束。 [HierarchyController.java](../../../../../backend/app/src/main/java/com/trs/simulation/api/HierarchyController.java) · [EventRunPolicy.java](../../../../../backend/app/src/main/java/com/trs/simulation/runtime/EventRunPolicy.java)

## 实测证据

| 实测范围 | 结果 |
| --- | --- |
| JDK 21，`mvn -B -o verify`，使用工作站 Maven 设置 | 退出 0，182 个后端测试全部通过，Spotless 检查及生产打包成功。 |
| `pnpm test`，`pnpm build --outDir <隔离产物目录>` | 退出 0，14 个文件共 86 个前端测试通过，生产构建成功。Vite 仍报告既有 chunk 体积提示。 |
| `python -B docs/development/acceptance/stage-06/resolution-evidence/architecture.py` | 退出 0，`bootstart → app → common`，阶段五循环依赖检查通过。 |
| `python -B -m unittest discover -s scripts/acceptance -p 'test_stage*.py'` | 退出 0，101 项门禁测试通过。保护文件与已登记可信提交一致。 |
| `python -B jvm-request-recovery.py --java <JDK21> --jar <本次打包 JAR> --output <新隔离目录>` | 退出 0。真实先后两个 JVM 使用同一个 SQLite。覆盖入队写入前、入队后领取前、领取后与模型开始前、模型调用中断、用户暂停及 Action 已提交后。请求 ID 和因果坐标对账一致，设备恢复 Action 只有一张成功收据。实际 loopback SDK 协议报文的模型输出限制为 4096。 |

先行回归以原候选收到 400 `Invalid rule authorization` 复现缺少研判响应的行为。新增实现后，规则验证、同刻确定性工作与研判排序、合并、历史分支、预算停止、外部候选权限及审批因果的新增测试已随全量测试执行。真实 JVM 原始前后状态、事件与收据为合成设备证据。 [测试索引](evidence/index.json) · [原始 JVM 对账](evidence/jvm-request-recovery.json) · [执行夹具](fixtures/jvm-request-recovery.py)

## 当前审批边界

6A 真实执行证据已形成。第六阶段正式验收仍要求对应的独立测试方法、状态断言及证据驱动全部绑定，并按既定流程冻结第二层。 [首批独立审查](execution-binding-review.md)

设备综合正式验收存在可复现的契约冲突。保持冻结标准和真实审计事件，当前 `STAGE6-DEVICE-E2E` 的七个带研判断言在加入实际 `REASONING_REQUEST_CLAIMED` 后报 `unapproved device event`。控制组完全使用冻结要求构造，通过同一真实匹配函数。冲突只针对匹配器兼容性，未将该控制组记作实际 6C 业务验证。需要负责人决定如何在保留完整事件归档及既有业务断言的前提下登记必要的生命周期事件。建议在明确设备契约处理决定后核对 6B 开工条件。 [七项断言及真实事件摘录](evidence/device-audit-compatibility.json)

## 6A 收尾验证

本次生产代码和迁移与 6A 实施提交一致。新增独立测试输入、JVM 夹具及报告驱动。完整后端 `mvn -B -o verify` 通过 202 项，其中 20 项为本次新增的 16 个研判方法和 4 个权限方法。前端 86 项、生产构建、架构检查及 101 项门禁测试均通过。实际执行命令、报告摘要和原始回归观测随证据索引保存。 [收尾证据索引](evidence/index.json)

- `STAGE6-REQUEST` 及 `STAGE6-AUTHORITY` 已固定类、方法、命令、夹具摘要和类型化输出路径。新增控制验证了同窗合并、跨窗隔离、领取后新请求、纯 ECA 零模型、Worker 读取旧版本后的 Action 拒绝、40 次成功 Action 上限及原目标与研判独立。两份正式绑定驱动分别有 10 个和 2 个冻结断言仍为 `BLOCKED`，两条命令均退出 2。 [执行绑定及缺口列表](execution-bindings.json)
- 真实双 JVM 同一 SQLite 的原六个故障与暂停观测保持归档。另一次双 JVM 夹具用三个独立运行分别执行审批批准、拒绝、过期，启动后先对账原候选和等待状态。三例时间和原 Action 收据一致，仅批准例的状态版本从 1 到 2。复验同时执行三次本地 MCP 只读协议调用、非故障对照及导入前后 Fork。 [原始研判恢复](evidence/jvm-request-recovery.json) · [真实 JVM 审批恢复](evidence/approval-recovery.json)
- 真正的 SDK Action 响应在停止返回后延迟回传。原请求由 `RUNNING` 转为 `CANCELLED`，持久 lease 由 13 清空，时间、状态及原收据保持一致，未执行 RESET。取消连接可能已断开，因此该观测只证明实际延迟回传尝试与无额外效果。 [取消原始记录](evidence/cancel-lease.json)

七项限量修订的版本记录和独立对照已保存。匹配器既拒绝增加该辅助类型，也无法在辅助分类里核对请求 ID、轮次和重领；冻结变更校验同时拒绝把该字段作为执行绑定更新。原关键事件、顺序、计数、逻辑时点、因果、禁止事件和完整原始数组均保留。 [有限批准及版本记录](claim-audit-amendment-01.json) · [实际双重拒绝](evidence/claim-amendment-probe.json)

独立 Reviewer 批准 G-04 的夹具槽位。研判及权限绑定、受管 JVM 多故障和 6A 的历史类型化绑定仍需解决。**建议暂不进入 6B**，先明确这两个受保护能力边界的处理方式并完成 6A 剩余执行绑定。 [最终独立审查](execution-binding-review.md) · [已批准槽位](../execution-binding-reviews.json)
