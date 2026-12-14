# 第一阶段开发记录

## 基线

2026-11-25 从 `main` 创建 `refactor/simulation-structure`。基线为 `95ce067282a350c8332699d90f16a9bd51a8c01d`，包含评审提交 `1e11b598` 之后的后端 Spotless 配置和开发、验收指南。初始工作区只有未跟踪的 `.idea/`，保留原状。Flyway 最高版本为 V9。

| 同一 fixture 的回归参照 | 基线行为及候选复测 |
| --- | --- |
| 银行 Mock，`HierarchicalFrameworkIntegrationTest` | 首轮写入一笔交易，账户总余额为 1,200,000,000 分，收据引用 `demo-initial`，重试原命令复用结果。四轮时业务评价为 `SUCCEEDED`。 |
| 信息 Mock，`HierarchicalFrameworkIntegrationTest` | 一轮截止时运行结束原因是 `OBJECTIVE_NOT_MET`；八轮时为 `SUCCEEDED`，相关共享和同步边已禁用，响应任务成功。 |
| 回放与历史分支，`ContinuationIntegrationTest`、`HierarchicalFrameworkIntegrationTest` | 分支读取指定事件对应的精确快照，保持祖先时钟，隔离父分支状态与未来注入。回放读取无需调用模型。 |
| 文字目标和历史证据，`HierarchyModelContractTest` | 有效引用可在首轮提前完成，业务记录为 `NO_CONDITIONS`；已执行 Action 的历史结果与最终图谱视图分开。下一轮只复用当前版本的查询证据。 |
| 排名、缓存、权限，`ObjectiveGraphQueryTest`、`HierarchyGatewayIntegrationTest` | 启用、有向关系上的简单路径保留并列，深度受限报告不完整。等价请求在同 runId、version 与确切授权范围命中，运行、分支、版本或范围不同则隔离。版本冲突、越权、取消均保留现有裁定。 |
| Action 事务，`SimulationIntegrationTest` 新特征 | 快照写入失败时，状态、事件、回放和幂等键同步回滚。重试同键产生连续的 `USER_INTERVENTION → ACTION_PROPOSED → ACTION_ACCEPTED → WORLD_STATE_CHANGED` 序列。 |
| 播放，`RunStudio.test.ts` 扩展 | 从历史位置自动前进，只 GET 对应事件的回放接口，到末端停止。 |

比对使用测试中的业务结果、事件类型与顺序及快照内容，随机生成的运行 ID 和实际耗时仅用于定位。

## 交付

- 完成包迁移和运行边界拆分。按非空行计，`RunService` 从 1,442 行降到 751 行，`HierarchicalCoordinator` 从 1,083 行降到 478 行。路径、依赖、偏差与回滚点见 [REFACTOR_MAP.md](REFACTOR_MAP.md)。
- 新增回滚和 SSE 续传集成测试。SSE 测试在真实 Spring HTTP 端口比对 `Last-Event-ID` 续传结果、事件查询 JSON 和持久化日志，验证读取后原事件不变。回滚和定时播放特征断言分别先在拆分前通过。
- REST 继续通过原有生命周期、Action、查询与回放入口工作。业务 DTO 字段、构造器、事件名、持久化格式与 API 映射沿用原实现。V1–V9 文件保持原样。空库迁移、旧世界目录迁移、冻结运行读取、回放和分支的自动化测试通过。
- 当前提交为独立的第一阶段开发提交。可用 `git log -1 -- docs/development/PROGRESS.md` 查阅提交号。

## 实际验证

| 时点 | 命令与结果 |
| --- | --- |
| 修改前 | 后端 Maven `test`，92 项通过，0 失败、0 跳过。前端 `pnpm.cmd test`，82 项通过。 |
| 修改前 | `pnpm.cmd build` 在沙箱默认 `dist` 清理时返回 EPERM。使用 `pnpm.cmd build --outDir <临时目录>` 后通过。 |
| 分批迁移 | 领域和配置集成测试 16 项，Action、图谱、领域回归 21 项，HTTP、运行终止与模型契约 32 项，运行时专项 43 项，协调器专项 23 项，均通过。 |
| 修改后 | 后端 Maven `-B -o -s <本机 Maven 设置> test`，94 项通过，0 失败、0 错误、0 跳过。 |
| 修改后 | Maven `-pl app,bootstart spotless:apply spotless:check` 通过。当前包的 import 依赖图无跨包环。 |
| 修改后 | `pnpm.cmd test`，82 项通过。`pnpm.cmd build` 在本机默认 `dist` 通过，Vite 保留基线已有的分块体积提示。 |

本机 Maven 首次在沙箱内无法访问依赖库，随后用已配置的本机 Maven 缓存完成验证。包迁移期间有编译期可见性及 import 错误，已修正。一次 Spring 上下文因残留旧包字节码出现 Bean 同名，后续清理 Maven 产物并重新测试通过。模型验证使用 Mock 与本地模型协议 fixture。独立人工验收、实际浏览器操作和外部模型服务联调未执行。

## 后续阶段登记

| 现有行为 | 计划阶段 |
| --- | --- |
| 旧查询事件可能缺少 `scopeIds`，查询完整性和可见范围逻辑分散。 | 阶段 2 统一可见性，阶段 5 扩展外部覆盖范围语义。 |
| 历史 Action 证据通过相邻事件序号关联。 | 阶段 2 引入显式 Action 关联，阶段 4 扩展因果链。 |
| `complete_objective` 与运行终止耦合，未来轮次约束和证据充分性仍受现有提示词及规则限制。 | 阶段 3 明确完成、评价及终止门禁，阶段 6–7 增强证据与评价。 |
| 时钟随轮次推进，每轮最多处理 10 条到期输入。 | 阶段 3 调整时钟与持久化调度。 |

## 第一阶段独立验收（第 1 次）

- 基线 `95ce067282a350c8332699d90f16a9bd51a8c01d`，候选 `2e3e8f048cfbbe76cd43b59f3eb6c47c352a63e0`。
- 结论 `BLOCKED`。31 项必验中 30 项通过。G-01 缺开发前冻结清单及批准记录，自动 Stage Gate 尚无脚本可执行。
- 候选后端 94 项、前端 82 项通过，前端生产构建成功。基线 HTTP 与候选的银行、信息及分支记录零差异。候选重新读取基线数据库的三条历史运行，零差异。
- `nextStageAllowed=false`。[验收报告](acceptance/stage-01/attempt-01/review.md)、[机器可读结果](acceptance/stage-01/attempt-01/result.json)、[证据索引](acceptance/stage-01/attempt-01/evidence-index.json)。

## 第一阶段独立验收（第 2 次）

- 本轮候选 `2e3e8f048cfbbe76cd43b59f3eb6c47c352a63e0`。获批清单为事后补录，首轮报告与 `BLOCKED` 记录完整保留。
- 自动 Stage Gate 结论 `PASSED`，退出 `0`，`nextStageAllowed=true`。
- [第二次验收报告](acceptance/stage-01/attempt-02/review.md) · [门禁报告](acceptance/stage-01/attempt-02/gate-report.json) · [第二次机器可读结果](acceptance/stage-01/attempt-02/result.json)

## 第二阶段开发完成，待验收

- 基线 `2708c13de67db48877bf54c5e11929c9187a758a`，候选 `356ea246171d6bcc252747b08301d82ae8e801f1`。46 项必验清单经项目负责人批准后，于 2026-11-26 11:21:10（UTC+8）冻结。候选 SHA 单独登记。
- 完成本体约束、统一状态提交与可见性、持久化幂等收据和显式 Action 证据关联。新增 V10，兼容原 V1–V9 与历史记录。
- 后端 105 项、前端 82 项与 Stage Gate 回归 30 项通过。Spotless、前端生产构建与隔离 Mock HTTP 冒烟通过。独立验收和阶段准入待执行。
- [冻结清单](acceptance/stage-02/check-manifest.json) · [候选登记](acceptance/stage-02/candidate.json) · [开发报告](acceptance/stage-02/development.md)

## 第二阶段独立验收（第 1 次）

- 候选 `356ea246171d6bcc252747b08301d82ae8e801f1`，基线 `2708c13de67db48877bf54c5e11929c9187a758a`。
- 结论 `FAILED`。46 项必验中 38 项通过，8 项失败。自动门禁退出 `1`，`nextStageAllowed=false`。
- 待修复旧银行转账兼容回归 STAGE02-001，以及显式委派范围遗漏 STAGE02-002。
- [验收报告](acceptance/stage-02/attempt-01/review.md) · [门禁报告](acceptance/stage-02/attempt-01/gate-report.json) · [机器可读结果](acceptance/stage-02/attempt-01/result.json)

## 第二阶段缺陷修复完成，待重新验收

- 新候选 `fc7b03d5fedce90b7fc0bf792ee0cb833a6f4d89`，基线仍为 `2708c13de67db48877bf54c5e11929c9187a758a`。冻结材料和第一次验收记录保留。
- STAGE02-001 修复模板录入上限误用于运行余额的问题，保留金融不变量。STAGE02-002 修复派生交易越过显式任务范围的问题，统一查询、能力、Action、审计与证据的有效范围。
- 后端 109 项、前端 82 项、原 Reviewer 后端夹具 15 项、门禁回归 30 项通过。生产构建、Chromium 双版本回归、HTTP 同输入对比、V9 历史库重开及并发提交复测通过。
- [修复候选登记](acceptance/stage-02/candidate.json) · [修复与测试证据](acceptance/stage-02/development.md#修复验证)

## 第二阶段独立验收（第 2 次）

- 基线 `2708c13de67db48877bf54c5e11929c9187a758a`，修复候选 `fc7b03d5fedce90b7fc0bf792ee0cb833a6f4d89`。冻结清单、批准记录和原始基线逐字节一致，首轮 `FAILED` 记录与证据保留。
- 46 项必验和累计回归均通过。后端基线 94 项、候选 109 项，两版前端各 82 项及生产构建成功。原样复测旧候选及修复候选，关闭 STAGE02-001 与 STAGE02-002。
- 自动 Stage Gate 退出 `0`，`nextStageAllowed=true`。
- [第 2 次验收报告](acceptance/stage-02/attempt-02/review.md) · [门禁报告](acceptance/stage-02/attempt-02/gate-report.json) · [证据索引](acceptance/stage-02/attempt-02/evidence-index.json)

## 第三阶段开发完成（待独立验收）

- 分支 `feat/simulation-clock-scheduler`，基线 `9a266333d0a7f5c08282068643da6840d1a42d9b`，候选 `2cf4ad3f7d963d9bd32a16b9db38f2652afe4c90`。
- 批准后的 60 项清单于 `2026-11-26T15:04:16.8344445+08:00` 冻结，SHA-256 为 `3ce65d029034063d1761976e4d6d7dfa7528f3b4efc9750192a03decb7647c3b`。准入采用自动 Stage Gate。
- 新增版本化的严格模拟时钟、V11 持久化调度、按审计序号的历史分支与冻结评价策略。保留旧场景轮次契约。
- 后端 119 项、前端 83 项、门禁自测 32 项通过。Spotless、生产构建、HTTP、SQLite 重开和 SSE 续读通过。
- [开发报告及证据](acceptance/stage-03/development.md) · [候选登记](acceptance/stage-03/candidate.json) · [冻结清单](acceptance/stage-03/check-manifest.json)

## 第三阶段独立验收（第 1 次）

- 基线 `9a266333d0a7f5c08282068643da6840d1a42d9b`，候选 `2cf4ad3f7d963d9bd32a16b9db38f2652afe4c90`。四份冻结文件、批准记录及两份指南摘要核对通过，第一、第二阶段的准入记录保持原样。
- 60 项必验全部执行，57 项通过、3 项失败。STAGE03-001 为严格时钟待研判工作在中断或暂停后遗漏，涉及 G-10、S3-04、S3-05。
- 候选后端 119 项、前端 83 项通过，生产构建成功。Stage Gate 退出 `1`，`nextStageAllowed=false`，第四阶段未获准入。
- [独立验收报告](acceptance/stage-03/attempt-01/review.md) · [机器可读结果](acceptance/stage-03/attempt-01/result.json) · [证据索引](acceptance/stage-03/attempt-01/evidence-index.json) · [Stage Gate 报告](acceptance/stage-03/attempt-01/gate-report.json)

## 第三阶段 STAGE03-001 修复（待重新验收）

- 首次候选 `2cf4ad3f7d963d9bd32a16b9db38f2652afe4c90`，修复候选 `68898b543c680ea926b61b06569b2bd0c2c9a750`，基线 `9a266333d0a7f5c08282068643da6840d1a42d9b`。
- 投递审计与待研判检查点同事务保存。恢复原时点、原轮次和未完成的工作，并依据已落盘 Action 检查点保证幂等。未完成研判继续阻止自然终止。
- 后端 123 项、前端 83 项、门禁自测 32 项和首轮原版 Java 夹具 27 项通过。生产构建、真实进程重启、历史库重开、HTTP、并发、浏览器、图谱及证据回归通过。
- [修复报告与证据](acceptance/stage-03/development.md#stage03-001-修复与重新验收候选) · [候选登记](acceptance/stage-03/candidate.json) · [首次独立验收](acceptance/stage-03/attempt-01/review.md)

## 第三阶段独立验收（第 2 次）

- 基线 `9a266333d0a7f5c08282068643da6840d1a42d9b`，修复候选 `68898b543c680ea926b61b06569b2bd0c2c9a750`。原始批准、基线、清单和首轮报告保留。
- 原冻结 60 项必验及累计回归全部通过，关闭 STAGE03-001。首轮夹具在旧候选复现失败，在修复候选通过。真实应用进程重启验证未完成研判继续，已经接受的 Action 未重复提交。
- 候选后端 123 项、前端 83 项通过，生产构建通过。Stage Gate 退出 `0`，`nextStageAllowed=true`，第四阶段获得准入。
- [独立验收报告](acceptance/stage-03/attempt-02/review.md) · [机器可读结果](acceptance/stage-03/attempt-02/result.json) · [证据索引](acceptance/stage-03/attempt-02/evidence-index.json) · [Stage Gate 报告](acceptance/stage-03/attempt-02/gate-report.json)

## 第四阶段开发完成（待独立验收）

- 分支 `feat/eca-propagation`，基线 `f67ef4851405f91f2b8ce56d01f7b0a99860e7ec`，候选 `b7e2f1937f0791ad664f27b55555f3d21fdc9078`。
- 获批的 79 项清单于 `2026-11-27T09:12:57.1790244+08:00` 冻结，SHA-256 为 `7daf69e50b80012ea9876a28605a57b9240cc092678456ad01b84805383e50a0`，使用自动 Stage Gate。
- 实现严格事件模式的 ECA 传播、受控系统规则身份、V13 持久工作、历史分支、规则管理和因果审计。
- 后端 132 项、前端 86 项、门禁自测 34 项通过。Spotless、生产构建、V12 历史数据迁移、隔离 HTTP 与真实进程重启通过。
- [开发报告与证据](acceptance/stage-04/development.md) · [候选登记](acceptance/stage-04/candidate.json) · [冻结清单](acceptance/stage-04/check-manifest.json)

## 第四阶段独立验收（第 1 次）

- 基线 `f67ef4851405f91f2b8ce56d01f7b0a99860e7ec`，候选 `b7e2f1937f0791ad664f27b55555f3d21fdc9078`。冻结清单、批准和前置阶段门禁已核对。
- 79 项必验和累计回归通过。设备 T0/T1/T2 传播零模型调用，规则收据和因果引用可追溯。同一 SQLite 跨 JVM 恢复、父子分支隔离、V9/V10/V12 升级与真实浏览器规则管理通过。
- 后端 132 项、前端 86 项及生产构建通过。Stage Gate 退出 `0`，`nextStageAllowed=true`，第五阶段获得准入。
- [独立验收报告](acceptance/stage-04/attempt-01/review.md) · [机器可读结果](acceptance/stage-04/attempt-01/result.json) · [证据索引](acceptance/stage-04/attempt-01/evidence-index.json) · [Stage Gate 报告](acceptance/stage-04/attempt-01/gate-report.json)

## 第五阶段开工准备（待批准）

- 已核对第四阶段第一次独立验收及候选完整 SHA。79 项通过，Stage Gate 退出 0、`nextStageAllowed=true`。已准入的候选与合入后的 `main` 在后端、前端及脚本代码一致；历史独立验收材料保留原记录。
- 开发分支 `feat/knowledge-graph-expansion`，基线 `2aa1f0b2344393304ca966b64f42669658ea12dd`。基线完整后端 132 项、前端 86 项、门禁单测 34 项通过；Spotless 与生产构建通过，Vite 保留既有分块体积提示。
- 草案包含第四阶段冻结的 79 项累计检查、第五阶段新增 21 项必验和真实只读 MCP 联调条件项。新增场景采用 Reviewer 独立 Mock 和本地 MCP 协议服务；默认不启用真实业务源和外部 LLM，拟沿用自动 Stage Gate。
- [开发基线与第四阶段收尾记录](acceptance/stage-05/baseline.json) · [第五阶段必验清单草案](acceptance/stage-05/check-manifest.draft.json)

## 第五阶段输入冻结（开发中）

- 项目负责人明确批准验收清单及自动 Stage Gate 准入，接收记录时间 2026-11-27T11:37:10.3187195+08:00，冻结时间 2026-11-27T11:37:46.218553+08:00。
- 冻结 SHA-256 为 4a9da357bc353a32c41635f86b7dad51f767106b2380d39905728bcb4e71fbad。候选 SHA 待开发完成后单独登记。
- [冻结清单](acceptance/stage-05/check-manifest.json) · [校验文件](acceptance/stage-05/check-manifest.sha256)

### 第五阶段首批开发进展（开发中）

- 实现操作人只读查询、候选确认、V14 原子导入、状态保护、断源回放与分支隔离，接入第五阶段门禁。
- 本轮后端 142 项、前端 86 项、门禁自测 37 项通过，Spotless 和生产构建通过。动态授权及证据缓存覆盖等工作尚在第五阶段开发范围内。
- [开发进展及测试记录](acceptance/stage-05/development.md)

### 第五阶段授权与覆盖修订（开发中）

- 继续使用已冻结清单。持久化按角色对新导入对象的读权及独立的本地 Action 授权，保留显式任务范围与历史分支隔离。
- 运行缓存和当前目标证据按覆盖修订校验。后端 145 项、前端 86 项、门禁单测 37 项通过，Spotless 和生产构建通过。
- [第五阶段开发与测试记录](acceptance/stage-05/development.md)

## 第五阶段开发完成（待独立验收）

- 分支 `feat/knowledge-graph-expansion`，基线 `2aa1f0b2344393304ca966b64f42669658ea12dd`，候选 `28b903253a2f73da33b60a9a0e836eaf8daae92e`。
- 保留批准后冻结的 100 项必验和 1 项条件检查，清单 SHA-256 为 `4a9da357bc353a32c41635f86b7dad51f767106b2380d39905728bcb4e71fbad`，自动 Stage Gate 等待独立验收结果。
- 交付只读外部接入、智能体候选申请、持久化审批与撤销、分币种评价、字段来源、覆盖修订及历史分支。导入不推进逻辑时间或进入 ECA 业务传播。
- 后端 151 项、前端 86 项、累计专项 47 项及门禁单测 37 项通过。生产构建、原 HTTP/SSE/浏览器回归、V9/V10/V12/V13 回放、前置阶段与第五阶段真实进程重启通过。
- [第五阶段候选登记](acceptance/stage-05/candidate.json) · [开发报告](acceptance/stage-05/development.md) · [冻结清单](acceptance/stage-05/check-manifest.json)

## 第五阶段独立验收（第 1 次）

- 原始基线 `2aa1f0b2344393304ca966b64f42669658ea12dd`，候选 `28b903253a2f73da33b60a9a0e836eaf8daae92e`。第四阶段通过记录、冻结清单及原批准记录核对通过。
- 100 项适用必验中 95 项通过、5 项失败，真实只读业务 MCP 条件不适用。待修复 STAGE05-001 包循环、STAGE05-002 分支字段来源丢失、STAGE05-003 局部证据错误完成外部全图目标。
- 候选后端 151 项、前端 86 项及生产构建通过。Stage Gate 退出 `1`，`nextStageAllowed=false`，第六阶段未获准入。
- [独立验收报告](acceptance/stage-05/attempt-01/review.md) · [机器可读结果](acceptance/stage-05/attempt-01/result.json) · [证据索引](acceptance/stage-05/attempt-01/evidence-index.json) · [Stage Gate 报告](acceptance/stage-05/attempt-01/gate-report.json)

## 第五阶段缺陷修复（待重新验收）

- 原候选 `28b903253a2f73da33b60a9a0e836eaf8daae92e`，修复候选 `177f62657eb800760a9263ed23989f1fb30596af`。原基线 `2aa1f0b2344393304ca966b64f42669658ea12dd`、冻结清单 SHA-256 `4a9da357bc353a32c41635f86b7dad51f767106b2380d39905728bcb4e71fbad`、批准及第一次独立验收记录保留。
- STAGE05-001 将冻结配置移至无业务依赖的共享契约。STAGE05-002 按历史分支截点保留原始来源运行与事件序号。STAGE05-003 由服务端区分局部与外部全图目标并验证证据范围，覆盖未验证时记录待补数据。
- 后端 155 项、前端 86 项、累计原夹具 66 项及门禁单测 37 项通过。架构检查、Spotless、生产构建、真实 JVM 的分支来源、待研判和 ECA 恢复复测通过。
- [复验候选登记](acceptance/stage-05/candidate.json) · [缺陷根因与实际测试证据](acceptance/stage-05/development.md) · [第一次独立验收](acceptance/stage-05/attempt-01/review.md)

## 第五阶段独立验收（第 2 次）

- 原始基线 `2aa1f0b2344393304ca966b64f42669658ea12dd`，修复候选 `177f62657eb800760a9263ed23989f1fb30596af`。冻结批准、两份指南、首轮四份验收记录及 335 项原始证据均核对。
- 100 项适用必验中 98 项通过、2 项失败，真实只读 MCP 业务联调条件不适用。原始夹具在旧候选上复现，在新候选通过。STAGE05-001、STAGE05-002 关闭，STAGE05-003 仍开放，影响 `E2E-K`、`S5-15`。
- 新的范围对照验证合法局部目标仍可完成。含逻辑时刻的全数据源目标仍会用外部覆盖 UNKNOWN 的局部证据完成。37 项门禁单测、候选后端 155 项、前端 86 项及构建均通过，独立 Stage Gate 退出 `1`，第六阶段未获准入。
- [独立验收报告](acceptance/stage-05/attempt-02/review.md) · [机器可读结果](acceptance/stage-05/attempt-02/result.json) · [证据索引](acceptance/stage-05/attempt-02/evidence-index.json) · [Stage Gate 报告](acceptance/stage-05/attempt-02/gate-report.json)

## 第五阶段第二次缺陷修复（待第三次独立验收）

- 本轮仅修复 STAGE05-003（E2E-K、S5-15）。原夹具在 `177f62657eb800760a9263ed23989f1fb30596af` 上确认，旧逻辑把评价时刻误用为局部范围依据。修复后，目标完成、运行终止及最终报告共用服务端证据充分性校验。无明确范围的全量请求待补证；可证实的当前图谱局部目标和明确来源记录的授权存在性目标仍可完成。
- 分支 `feat/knowledge-graph-expansion`，新候选 `c5293b03c59a5f4909a87d24d52ce1fcdb3ec259`，原基线 `2aa1f0b2344393304ca966b64f42669658ea12dd`。冻结清单摘要 `4a9da357bc353a32c41635f86b7dad51f767106b2380d39905728bcb4e71fbad`、原批准记录及前两次独立验收保存。真实业务 MCP 保留原批准适用条件。
- 开发自测通过后端 160 项、前端 86 项、原验收与累计回归 71 项、门禁单测 37 项、架构检查、后端打包及前端生产构建，实际 JVM 复测了待研判、活跃任务、ECA 和分支来源恢复。下一阶段准入等待第三次独立验收结果。
- [第三次验收候选](acceptance/stage-05/candidate.json) · [缺陷根因与测试证据](acceptance/stage-05/development.md) · [第二次独立验收](acceptance/stage-05/attempt-02/review.md)

## 第五阶段独立验收（第 3 次）

- 原始基线 `2aa1f0b2344393304ca966b64f42669658ea12dd`，候选 `c5293b03c59a5f4909a87d24d52ce1fcdb3ec259`。冻结清单、批准、两份指南及前两轮验收记录和原始证据已逐项核验。
- 100 项适用必验中 98 项通过，`E2E-K`、`S5-15` 未通过，真实业务 MCP 保持原批准不适用。STAGE05-001、STAGE05-002 复验通过，STAGE05-003 仍开放。
- 旧候选的原夹具复现了缺陷，新候选通过原夹具。新增 14 个范围对照中，外部全量文字目标配 `RUN_GRAPH` 仍可用 UNKNOWN 的局部证据误完成，另有三种明确局部表达被拒绝。
- 47 条冻结验证命令、后端候选 160 项、前端 86 项及生产构建通过。Stage Gate 退出 `1`，第六阶段未获准入。
- [独立验收报告](acceptance/stage-05/attempt-03/review.md) · [机器可读结果](acceptance/stage-05/attempt-03/result.json) · [证据索引](acceptance/stage-05/attempt-03/evidence-index.json) · [Stage Gate 报告](acceptance/stage-05/attempt-03/gate-report.json)

## 第五阶段专项架构调整（待第四次独立验收）

- 负责人批准 `STAGE05-003` 专项方案后，在 `feat/knowledge-graph-expansion` 修复。新候选 `dc602d74da2957155fcf489c734d3c31d04a8fa4`，原开发基线 `2aa1f0b2344393304ca966b64f42669658ea12dd`，冻结清单摘要 `4a9da357bc353a32c41635f86b7dad51f767106b2380d39905728bcb4e71fbad`。原批准、前三轮验收资料和门禁标准保留。
- 阶段五文字目标随场景冻结结构化契约，记录范围、完整性、证据绑定和观测时间。冲突明确记录并延后完成，三种明确局部目标可正常完成。完成事件、重验、终止与最终研判共用服务端证明。
- 开发自测通过后端 170 项、前端 86 项、原验收及累计回归 86 项和门禁单测 37 项。第三轮 14 项原样夹具、外部点查、架构检查、生产构建及真实进程恢复通过。第五阶段待第四次独立验收。
- [第四次候选](acceptance/stage-05/candidate.json) · [开发报告](acceptance/stage-05/development.md) · [专项设计和批准](review/stage-05/objective-contract-approval.json)

## 第五阶段独立验收（第 4 次）

- 原始基线 `2aa1f0b2344393304ca966b64f42669658ea12dd`，候选 `dc602d74da2957155fcf489c734d3c31d04a8fa4`。冻结清单、批准、两份指南及前三轮验收记录和原始证据已逐项核验。
- 100 项适用必验中 98 项通过，`E2E-K`、`S5-15` 未通过，真实业务 MCP 保持原批准不适用。STAGE05-001、STAGE05-002 复验通过，STAGE05-003 仍开放。
- 旧候选上复现第三轮 4 个失败，本轮原样 14 项均通过。新增 6 项排名域对照中，要求覆盖起点后所有路径的目标仍能用限定单一终点的搜索结果完成，单终点最高计数 1，全域最高计数 2。
- 47 条冻结验证命令、后端候选 170 项、前端 86 项及生产构建通过。Stage Gate 退出 `1`，第六阶段未获准入。
- [独立验收报告](acceptance/stage-05/attempt-04/review.md) · [机器可读结果](acceptance/stage-05/attempt-04/result.json) · [证据索引](acceptance/stage-05/attempt-04/evidence-index.json) · [Stage Gate 报告](acceptance/stage-05/attempt-04/gate-report.json)

## 第五阶段路径排名证据绑定修复（待第五次独立验收）

- 负责人批准 `STAGE05-003` 专项修复。分支 `feat/knowledge-graph-expansion`，新候选 `bc16eafe3e8a058310689cff88786e1fb55ab979`，原基线 `2aa1f0b2344393304ca966b64f42669658ea12dd`，清单 SHA-256 `4a9da357bc353a32c41635f86b7dad51f767106b2380d39905728bcb4e71fbad`。
- 全终点目标拒绝单终点证据并提示省略 `to` 后重查。固定终点目标接受匹配参数。完成、历史重验、终止及研判统一核对有效查询参数和搜索完整性。
- 后端 175 项、前端 86 项、原验收及累计回归 92 项、第四轮原样 6 项、门禁单测 37 项均通过。生产构建、源码及字节码架构检查、待研判及活跃任务、ECA、断源和历史分支的实际 JVM 回归均完成。第五阶段待第五次独立验收。
- [第五次候选登记](acceptance/stage-05/candidate.json) · [开发报告及证据](acceptance/stage-05/development.md) · [第四轮验收报告](acceptance/stage-05/attempt-04/review.md) · [专项批准](review/stage-05/path-ranking-proof-approval.json)

## 第五阶段独立验收（第 5 次）

- 原始基线 `2aa1f0b2344393304ca966b64f42669658ea12dd`，候选 `bc16eafe3e8a058310689cff88786e1fb55ab979`。原冻结清单、批准、两份指南及前四轮验收记录和原始证据已核验。
- 100 项适用必验全部通过，含 `E2E-K`、`S5-15`。真实业务 MCP 条件沿用原批准的不适用状态。47 条冻结命令及累计回归通过，后端候选 175 项、前端 86 项及生产构建通过。
- STAGE05-001、STAGE05-002 复验通过，STAGE05-003 关闭。第四轮原样 6 项和新增的 19 项证明对照均通过。单终点证据被拒用于全终点目标，匹配终点和全终点查询可分别完成相应目标。
- Stage Gate 退出 `0`，`nextStageAllowed=true`，第五阶段验收通过并获准进入第六阶段。
- [独立验收报告](acceptance/stage-05/attempt-05/review.md) · [机器可读结果](acceptance/stage-05/attempt-05/result.json) · [证据索引](acceptance/stage-05/attempt-05/evidence-index.json) · [Stage Gate 报告](acceptance/stage-05/attempt-05/gate-report.json)

## 第五阶段收尾与准入登记

- 阶段五完成，通过候选 `bc16eafe3e8a058310689cff88786e1fb55ab979`。原始基线和冻结输入见总结。第五次验收为第六阶段准入依据。真实业务 MCP 条件沿用原批准。
- 五轮正式记录保留，关键轨迹、依赖及恢复对照和独立夹具随收尾文档存档。验收 SHA 与文档合并提交分别追溯。[阶段总结](acceptance/stage-05/summary.md) · [最终架构评审](review/stage-05/final-architecture-review.md) · [关键证据](review/stage-05/closeout/README.md)

## 第六阶段门禁适配准备（待批准）

- 已核对第五阶段第五次正式门禁退出 0、`nextStageAllowed=true`，通过候选 `bc16eafe3e8a058310689cff88786e1fb55ab979` 为当前 `main` 的祖先。[正式准入报告](acceptance/stage-05/attempt-05/gate-report.json)
- 准备检查使用 `main` 的 V3.0 文档修订提交 `c82a7d4f33de27acfe97b47ef28ee2d749ac4e0d`。现有门禁拒绝阶段6入口。现有门禁 37 项、后端 175 项、前端 86 项及独立输出目录的生产构建均通过。
- [第六阶段 Stage Gate 门禁适配方案](acceptance/stage-06/gate-adaptation-plan.md)已提交项目负责人审阅。待批准、适配实现和独立验证通过后，登记正式开发基线并生成验收清单草案。

## 第六阶段门禁适配完成（待独立验证）

- 项目负责人批准门禁基础设施适配，补充了版本保护、实际执行绑定、样例隔离、累计回归和证据归档要求。[批准记录](acceptance/stage-06/gate-adaptation-approval.json)
- 适配实现及开发自测完成。原门禁 37 项与扩展后 53 项均通过，阶段1～5正式通过记录复核一致。后端 175 项、前端 86 项及生产构建通过。真实 Chrome 和 JVM/SQLite 隔离样例通过。[实施报告](acceptance/stage-06/gate-adaptation-report.md) · [证据索引](acceptance/stage-06/gate-adaptation-evidence-index.json)
- 门禁基础设施候选为 `52b55444f9ae9874614b3f9d710200a2c764b85b`，独立验证待项目负责人安排。正式开发基线、验收清单草案和 6A 开发按独立验证结果与后续批准流程推进。[独立验证登记](acceptance/stage-06/gate-adaptation-verification.md)


## 第六阶段门禁基础设施独立验证（FAILED）

- 独立验证候选 `52b55444f9ae9874614b3f9d710200a2c764b85b`。原有 37 项及扩展后 53 项门禁测试、后端 175 项、前端 86 项、Spotless、生产构建和依赖检查通过。阶段1～5原门禁兼容及历史冻结字节已核验。
- 独立 Chrome HTTP/SSE、SQLite 事务回滚、双 JVM 与无故障对照样例通过。反向测试显示空泛轨迹可通过浏览器、JVM 与外部 LLM/MCP 检查，总体 FAILED 也可与全绿细项一同被接受。两项 MAJOR 开放，完整 CLI 正向准入链路未证实。
- 结论为 FAILED，当前候选不得纳入第六阶段正式开发基线。[独立验证报告](acceptance/stage-06/gate-adaptation-verification.md) · [证据索引](acceptance/stage-06/gate-adaptation-evidence-index.json)

## 第六阶段门禁第一次缺陷修复（待第二次独立验证）

- 已在失败候选 `52b55444f9ae9874614b3f9d710200a2c764b85b` 上用原样夹具复现五个反例，第一次独立报告和 274 份原始证据摘要保留。
- 适配已加入浏览器 HTTP/SSE 与后端对账、JVM 故障及业务收据恢复核验、真实 LLM/MCP 协议和审批绑定，以及总体结论核验。隔离样例的真实 CLI 正向退出 0，另外 15 项被拒绝，样例报告的准入字段为 false。
- 门禁 62 项、后端 175 项、前端 86 项、Spotless、生产构建和架构检查通过，阶段1～5通过记录重放一致。两项重大缺陷待独立复核。[修复报告](acceptance/stage-06/repair-01/report.md) · [修复证据](acceptance/stage-06/repair-01/evidence-index.json)
- 修复候选完整 SHA 为 `e76a4f2a25e6d256308fbdaecd0162fe75872fd9`。待负责人安排第二次独立验证。


## 第六阶段门禁基础设施第二次独立验证（FAILED）

- 待验候选 `e76a4f2a25e6d256308fbdaecd0162fe75872fd9`。首轮报告与 274 份摘要逐项通过。旧候选复现五个原样反例，新候选均拒绝。总体结论一致性缺陷关闭。
- 完整冻结及真实 Chrome/JVM 样例经 Stage Gate CLI 退出 0，样例 `nextStageAllowed=false`。62 项门禁测试、后端 175 项、前端 86 项、构建、格式、架构和历史兼容回归通过。
- 新边界用例复现单次 HTTP/SSE 占用两项独立浏览器场景，以及累计回归接受无状态占位证据。证据充分性 MAJOR 保持开放，候选不得纳入第六阶段正式开发基线。[独立验证报告](acceptance/stage-06/gate-verification-02/review.md) · [证据索引](acceptance/stage-06/gate-verification-02/evidence-index.json)

## 第六阶段门禁基础设施第二次专项修复

- 第二次专项修复及开发自测完成，待第三次独立验证。第六阶段正式开发和正式验收清单仍待各自批准，`S6-GATE-INFRA-001` 的独立验证状态保持开放。
- 证据契约 v2 增加浏览器实测场景绑定、无 runtime 的类型化状态校验和冻结断言匹配。隔离 CLI 正例通过，`nextStageAllowed=false`。 [批准记录](acceptance/stage-06/evidence-validation-redesign-approval.json) · [修复报告](acceptance/stage-06/repair-02/report.md) · [证据索引](acceptance/stage-06/repair-02/evidence-index.json)

## 第六阶段门禁基础设施第三次独立验证（PASSED）

- 候选 `46b1164adda4b4a7b81ee2bb966fd212e13ab9bc` 通过第三次独立验证，允许纳入第六阶段正式开发基线。S6-GATE-INFRA-001 已关闭，S6-GATE-INFRA-002、003 保持关闭。
- 前两轮七个原样反例在各自失败候选重现，本轮候选拒绝 v2 等价输入。独立 Chrome/JVM 等 5 条真实命令和 40 份绑定证据经隔离 Stage Gate CLI 退出 0，`nextStageAllowed=false`。后端 175 项、前端 86 项、门禁 70 项、构建、格式、架构及历史兼容均通过。
- 前两轮报告和 773 份证据摘要核对一致。正式开发基线登记、业务清单审批及业务验收各循既定流程。[第三次独立验证报告](acceptance/stage-06/gate-verification-03/review.md) · [证据索引](acceptance/stage-06/gate-verification-03/evidence-index.json)

## 第六阶段门禁基础设施正式完成

- 三轮独立验证结果依次为 FAILED、FAILED、PASSED。通过候选为 `46b1164adda4b4a7b81ee2bb966fd212e13ab9bc`，S6-GATE-INFRA-001、002、003 均已关闭。
- 项目负责人批准门禁基础设施纳入第六阶段正式开发基线。第六阶段尚未正式开工，基线登记、正式验收清单审批和冻结各循既定流程。 [基础设施总结](acceptance/stage-06/gate-adaptation-summary.md) · [最终证据归档](review/stage-06-gate/closeout/README.md)
- 基础设施合并提交 `35c099363dd31bb5da3d1b46c3e1128c4404df02`。合并后核对 13 个受保护 Git blob 与通过候选一致，后端、前端、门禁、构建、格式、架构和历史回归通过。 [集成结果](review/stage-06-gate/closeout/integration-results.json)

## 第六阶段正式开工准备（待批准和冻结）

- 正式开发分支为 `feat/stage-06-task-agents-workbench`，基线为 `e5f717dd6725715609748ae30c9f5a715531c103`。已登记两份 V3.0 指南摘要、前五阶段准入、可信门禁 `46b1164adda4b4a7b81ee2bb966fd212e13ab9bc` 及证据契约 v2。 [基线与实际测试](acceptance/stage-06/baseline.json)
- 基线实跑通过后端 175 项、前端 86 项、门禁 70 项、Spotless、生产构建、架构、五阶段历史重放及真实 Chrome/JVM 隔离 CLI。逐项核对 151 个生产最低覆盖；草案登记 154 条检查，含三项门禁缺陷专项回归。最终必验数量由批准的冻结清单确定。
- 实施顺序为 6A 事件驱动任务智能体、6B 可视化推演工作台、6C 综合业务推演闭环，分别自测后统一独立验收。真实 LLM、真实业务 MCP、预算及独立夹具和报告绑定待确认。当前状态为开工准备，等待项目负责人批准最终草案并完成冻结。 [验收清单草案及待确认事项](acceptance/stage-06/check-manifest.draft.json)

## 第六阶段验收清单冻结前预检（阻塞）

- 修订草案保留 154 项检查和 358 条原验证关联。已登记 65 个场景变体、历史夹具来源、阶段 3 参数化测试方法及 Maven 全量 XML 证据方案。原草案字节及摘要已归档。
- 已实测真实基线工作台的登录、HTTP、SSE 和 DOM，以及隔离 Maven、GRAPH、EVIDENCE 和阶段 3 专项。当前 v2 仍无法完整表达真实工作台的动态路由、认证快照与多源证据，主及逐故障点恢复和剩余夹具仍待绑定。
- 独立 Reviewer 复跑输出一致。46 个命令定义中 36 个结构通过，10 个仍待绑定。S6-C01 建议纳入，S6-C02 建议暂不纳入，均待项目负责人分别确认。冻结审查结论为阻塞，当前仍处于开工准备。 [冻结前审查](acceptance/stage-06/pre-freeze-review.md) · [逐项结构预检](acceptance/stage-06/pre-freeze/precheck-results.json)

## 第六阶段开工阻塞专项实施（待独立验证）

- 负责人批准两层冻结流程及真实产品最小门禁适配。指南升级 V3.1，保留 V3.0 原字节、154 项检查、358 条原关联、65 个场景变体及 151 项最低覆盖。 [批准记录](acceptance/stage-06/pre-freeze-resolution-approval.json)
- 基础设施候选为 `82ac18503f4df0e7beedb76808ed97e727684538`，两套完整 CLI 已用与该提交逐字节一致的 18 个保护文件复跑。81 项门禁和架构回归、175 项后端、86 项前端及 53 个独立历史用例通过。
- 本轮开发自测完成两层冻结保护、真实认证和动态浏览器观测、真实 SQLite 故障回滚及双 JVM 同库恢复。隔离真实产品 CLI 与原隔离 CLI 均退出 0，`nextStageAllowed=false`。正式开工仍待独立验证、负责人对真实服务与预算的决定、重新登记及第一层批准。 [实施报告](acceptance/stage-06/pre-freeze-resolution-implementation.md) · [证据索引](acceptance/stage-06/resolution-evidence/evidence-index.json)

## 第六阶段专项适配第一次定向修复（待第二次独立验证）

- 第一次专项独立验证为 FAILED。候选 `82ac18503f4df0e7beedb76808ed97e727684538` 的 S6-PREFREEZE-001、002 保持待独立验证。原可信门禁仍为 `46b1164adda4b4a7b81ee2bb966fd212e13ab9bc`。 [独立报告](acceptance/stage-06/pre-freeze-resolution-review/review.md)
- 定向修复候选 `8f647d8bc9c91030c47b0c6b8add08f3d87a8dcc` 已完成开发自测。真实产品和原隔离 CLI 均退出 0，`nextStageAllowed=false`。两个原始重大反例、本轮实际历史写请求及清册负例均由完整 CLI 拒绝。85 项门禁和架构回归、175 项后端、86 项前端通过。正式开工状态仍为阻塞。 [实施报告](acceptance/stage-06/pre-freeze-resolution-repair-01/report.md) · [实际证据索引](acceptance/stage-06/pre-freeze-resolution-repair-01/evidence-index.json)

## 第六阶段专项适配第二次定向修复（待第三次独立验证）

- 第二次专项独立验证为 FAILED。S6-PREFREEZE-001 和 S6-34 历史只读证据缺口已关闭，S6-PREFREEZE-002 保持开放。原组合反例在失败候选 `8f647d8bc9c91030c47b0c6b8add08f3d87a8dcc` 原样重放仍误退出 0。 [第二次独立报告](acceptance/stage-06/pre-freeze-resolution-review-02/review.md) · [原样重放](acceptance/stage-06/pre-freeze-resolution-repair-02/reproduction.md)
- 定向修复候选 `efa1ae32c09978991cdfe97b0434555fc0e2aee1` 开发自测完成。真实 Chrome 重连及双 JVM 同库恢复的完整 CLI 退出 0，`nextStageAllowed=false`。T04、T05、T06 的完整 CLI 均依据终止缺失或续读位置不符退出 1。全量门禁 95 项、后端 175 项、前端 86 项、Spotless、架构、生产构建及阶段 1～5 兼容回归通过。 [实施报告](acceptance/stage-06/pre-freeze-resolution-repair-02/report.md) · [证据索引](acceptance/stage-06/pre-freeze-resolution-repair-02/evidence-index.json)
- 可信门禁继续使用 `46b1164adda4b4a7b81ee2bb966fd212e13ab9bc`，正式基线保持 `e5f717dd6725715609748ae30c9f5a715531c103`。正式开工仍为阻塞，等待第三次专项独立验证及负责人后续决定。

## 第六阶段开工阻塞专项收尾

- 第三轮专项独立验证为 PASSED，S6-PREFREEZE-001、002 及 S6-34 历史只读证据缺口全部关闭。两份真实隔离完整 CLI 均退出 0，`nextStageAllowed=false`。项目负责人批准登记可信版本 `efa1ae32c09978991cdfe97b0434555fc0e2aee1`。证据契约 v2、`gass-workbench-v2`、18 个保护文件及两份 V3.1 指南摘要已登记。 [第三轮报告](acceptance/stage-06/pre-freeze-resolution-review-03/review.md) · [可信版本登记](acceptance/stage-06/trusted-infrastructure.json)
- 专项保留 154 项检查、358 条原关联、65 个场景变体及 151 项最低覆盖。三轮独立报告、原反例、真实 GASS 夹具和关键证据均已归档。正式基线的拟登记值为集成验证后的实际 `main`，原基线与原可信登记继续保留。 [专项总结](acceptance/stage-06/pre-freeze-resolution-summary.md) · [证据归档](review/stage-06-pre-freeze/closeout/README.md)
- 集成复跑通过后端 175 项、前端 86 项、门禁 95 项、生产构建、格式和架构。11 份历史门禁结果与 59 个原独立 Java 用例复验一致，真实工作台和双 JVM 同库恢复的隔离 CLI 退出 0，`nextStageAllowed=false`。 [集成证据](review/stage-06-pre-freeze/closeout/integration-results.json)
- 正式开工继续等待基线登记、真实 LLM/MCP 适用性及预算决定、第一层契约批准和冻结、6A 开工授权。第二层清单的正式冻结仍在 6A～6C 完成后办理。

## 第六阶段第一层业务验收契约准备

- 正式业务基线重登记为 GitHub `main` 的 `7b113cf277e854fdbc2e142af984dfdd8efa60b8`。原开发分支是新基线的后代，保留原准备提交 `91015bff64055bceef2365ab16c66e317e8a0ec1` 及拟登记提交。新登记引用 V3.1 指南、可信门禁 `efa1ae32c09978991cdfe97b0434555fc0e2aee1`、18 个保护文件、前五阶段准入及两次基础设施独立通过记录。 [业务基线](acceptance/stage-06/baseline.json) · [V3.0 基线](acceptance/stage-06/pre-freeze/baseline-v3.0.json) · [原测试证据索引](acceptance/stage-06/pre-freeze/baseline-v3.0-evidence/index.json)
- 当前基线复跑通过后端 175 项、前端 86 项、生产构建、Spotless 和架构。集成已有的 95 项门禁、11 份历史门禁、59 项历史 Java 和真实产品隔离结果按同代码树关联。 [基线测试记录](acceptance/stage-06/business-contract-precheck/baseline-tests.json)
- 第一层草案保留 154 项检查、358 条原验证关联、65 个场景变体和 151 项生产最低覆盖。固定既有历史输入及最低证据，后续按 6A、6B、6C 分批绑定实际接口、测试方法和 DOM，并保留独立审查链。 [草案](acceptance/stage-06/business-contract.draft.json) · [摘要](acceptance/stage-06/business-contract.draft.sha256) · [绑定计划](acceptance/stage-06/business-contract-precheck/execution-binding.md)
- 状态为待第一层冻结准备。首层仍需完成真实服务与预算决定、受保护的浏览器和设备类型化语义预期，之后方可批准冻结并另行授权 6A。 [独立预检](acceptance/stage-06/business-contract-precheck/review.md) · [负责人决策材料](acceptance/stage-06/business-contract-precheck/owner-decisions.md)

## 第六阶段第一层契约冻结前收尾

- 修订草案 SHA-256 为 `ff072a12107f904694a8dcb6584f01e4d255ec71a5587550d5f833d1b7b89903`。原草案、摘要和预检保留。独立 Reviewer 核对原 154 项标准、358 条关联、65 个变体、151 项最低覆盖和 18 个受保护文件。首层保护实测 2 个正例通过、163 个反例拒绝。 [修订草案](acceptance/stage-06/business-contract.draft.json) · [原草案归档](acceptance/stage-06/business-contract-precheck/history/3785c77685a5a3df91ccdcd216fe457c0188c69822f26b33962361eadd1662bc/business-contract.draft.json) · [独立预检](acceptance/stage-06/business-contract-precheck/review.md)
- 60 个浏览器断言已登记独立输入、正反向预期及观测来源，14 个设备场景已有前后状态和 preserve。银行一分转账与静态历史回放可独立推导完整事件数组，另外 12 项仍须补齐可信设备门禁要求的完整数组预期。448 个执行绑定路径允许按 6A～6C 落实，保留各研判故障的真实进程证据。 [逐场景索引](acceptance/stage-06/business-contract-precheck/scene-oracles.json) · [设备夹具](acceptance/stage-06/business-contract-precheck/device-scenario.json) · [逐路径计划](acceptance/stage-06/execution-binding-plan.json)
- 第一层状态为 `FIRST_LAYER_FREEZE_BLOCKED`。真实服务适用性及 4,096 Token 和其他专项预算继续待批准。两层冻结及 6A 开工均待后续授权。 [待决事项](acceptance/stage-06/business-contract-precheck/owner-decisions.md)

## 第六阶段外部服务适用性决定

- 负责人已批准 S6-C01、S6-C02、S5-C01 在本阶段不适用，保留检查及原要求。可信门禁口径预检为 151 项适用、3 项不适用，确定性 Mock、AgentScope SDK 本地协议、本地 MCP、失败及安全对照和累计回归继续强制。真实联调单独批准。 [最终批准材料](acceptance/stage-06/business-contract-precheck/owner-decisions.md)
- 12 项设备场景已补齐独立业务事件对账语义，现行可信门禁仍要求完整数组。修订草案 SHA-256 为 `e44de65176d581cd75498962e09885da1093f9ca7f915983dc7c05c09a9c33b2`。首层仍为 `FIRST_LAYER_FREEZE_BLOCKED`，确定性业务预算待确认，两层未冻结，6A 未开工。 [草案](acceptance/stage-06/business-contract.draft.json) · [场景索引](acceptance/stage-06/business-contract-precheck/scene-oracles.json)

## 第六阶段设备事件匹配专项

- 固定技术候选 `879110c4ca9a4dab42dafd6a69b7b53cf279e378` 通过定向独立验证。100 项门禁测试通过，含原 95 项，两层冻结保护保持。真实 GASS 设备隔离 CLI 正例退出 0，四项反例退出 1，全部 `nextStageAllowed=false`。完整设备原始事件及独立 SQLite 对账证据已归档。 [专项报告](acceptance/stage-06/business-contract-precheck/device-events-review.md) · [证据索引](acceptance/stage-06/business-contract-precheck/device-events-evidence/index.json)
- 草案 SHA-256 `53cd7791f3bb84510b9ea5ee86535b399cd735abdbfd0943269541c40fe621cc`。12 项关键事件及两项精确模式、原验收范围、448 个延期路径及已批专项预算均已登记。在正式设备多运行场景下，受保护观察器仍缺同运行前态采集路径，首层仍未满足冻结条件。原可信和正式基线保留，新版本和基线待负责人确认，两层未冻结，6A 未开工。 [草案](acceptance/stage-06/business-contract.draft.json) · [拟登记](acceptance/stage-06/business-contract-precheck/device-events-baseline-proposal.json) · [批准材料](acceptance/stage-06/business-contract-precheck/owner-decisions.md)

## 第六阶段设备前态采集收尾

- 最终可信候选 `6e35ba3cbbf98395efb6d10c3029e453784a04fd` 通过前态定向独立验证。原 100 项门禁及新增回归通过。真实基线的两个独立运行均在业务操作前取得各自前态，首窗前态缺失及第二窗借用第一窗前态均由完整隔离 CLI 拒绝。 [专项复验](acceptance/stage-06/business-contract-precheck/device-window-review.md) · [可信及正式基线拟登记](acceptance/stage-06/business-contract-precheck/device-window-baseline-proposal.json)
- 草案 SHA-256 为 `ba5573d9f7c71a7a86f46a0eb1d624de4a7eaa47a5ea54c77618bf03d2a260d2`，状态 `READY_FOR_OWNER_APPROVAL`。原 151 项适用、3 项不适用、业务预期、预算及 448 项绑定保留。实际 6A～6C 驱动按实施检查点绑定。原可信工具和正式基线保留，等待负责人确认可信版本及基线、批准并冻结第一层、明确授权 6A。 [最终审批材料](acceptance/stage-06/business-contract-precheck/owner-decisions.md)

## 第六阶段第一层冻结与 6A 开工（2026-12-01）

- 本地 main 与正式业务基线为 `5f516fb155353dcd02ff1ec3d6d8c4fca97e3f11`。原准备历史完整保留在 `feat/stage-06-task-agents-workbench`。历史工程验证适用于相同的后端、前端和 Docker 树。
- 最终可信门禁为 `6e35ba3cbbf98395efb6d10c3029e453784a04fd`。登记见 [可信门禁](acceptance/stage-06/trusted-infrastructure.json) 和 [基线](acceptance/stage-06/baseline.json)。18 个保护文件的 Git blob、两份 V3.1 指南及两轮专项归档逐项核对。最近一次专项独立验证记录 101 项门禁测试。
- 批准草案摘要 `ba5573d9f7c71a7a86f46a0eb1d624de4a7eaa47a5ea54c77618bf03d2a260d2` 在材料提交中留存。冻结时仅更新 `manifest.baselineCommit` 及 `manifest.baselineRecord`，后者从专项候选的基线提案切到正式 [基线](acceptance/stage-06/baseline.json)（摘要 `1c66686524342017238b7dae9462ac1fb5daec6de9624e76ca3c4c8bb65955e9`）。154 项检查、151 项适用、3 项不适用、358 条关联、65 个变体、151 项最低覆盖及 448 个延期执行路径保持原值。
- 批准收到后首次记录时间为 `2026-12-01T15:52:32.680593+08:00`，冻结时间为 `2026-12-01T15:55:34+08:00`。[第一层业务契约](acceptance/stage-06/business-contract.json) SHA-256 为 `0005ce0841a1203755946da300cc2b2e3a014c09b54c2ed39dc8c0eee51dfcc4`，冻结提交为 `78c45813ef1f356bf915c3d1df851342fb5952f0`。
- 独立 Reviewer 通过仓库外的负责人记录设置 `GASS_STAGE6_BUSINESS_APPROVAL`，记录 SHA-256 为 `6c32753eb25465b05330e50dceb449e5e0c635a7d432b176737460881b7df00e`。核对实际冻结提交、外部记录、Git 祖先关系及第一层保护校验后，6A 于 `2026-12-01T15:56:18+08:00` 开工。第六阶段正式业务验收安排在 6A～6C 完成后。

## 第六阶段 6A 实施检查点

- 开发分支实施提交为 `3aa430a1278eef48f2f28f318a5819796c423de9`。已实现 ECA 研判请求持久化、调度、合并与去重、Master/Worker 执行、隔离与预算、审批事件、暂停与同库恢复、幂等 Action 收据和按历史点继承待办。 [实施报告](acceptance/stage-06/6a/implementation.md)
- 后端 182 项、前端 86 项、生产构建、架构和 101 项门禁自测通过。两个真实 JVM 共用隔离 SQLite 覆盖五处恢复边界及用户暂停。实际本地模型协议每次输出上限为 4096 Token。 [证据索引](acceptance/stage-06/6a/evidence/index.json) · [执行绑定进度](acceptance/stage-06/6a/execution-bindings.json)
- 当前状态为 **6A 实施检查点待完整执行绑定审查，设备独立验收契约有已复现的兼容性问题**。七个冻结设备断言拒绝真实研判领取事件，现有契约、可信门禁及原始证据已保留。 [兼容性证据](acceptance/stage-06/6a/evidence/device-audit-compatibility.json)

## 第六阶段 6A 收尾与进入 6B 建议

- 收尾固定测试提交 `aac089946d3b0f1c4f3b6e1784a0747964428324`。生产源码仍对应 6A 实施提交 `3aa430a1278eef48f2f28f318a5819796c423de9`。后端 202 项（新增 20 项）、前端 86 项、101 项门禁测试、生产构建及架构检查通过。三种审批决定均以各自的独立运行跨两个真实 JVM 共用 SQLite 验证。迟到 SDK Action 取消观测及原始研判恢复另有各自证据。 [实施报告](acceptance/stage-06/6a/implementation.md) · [证据索引](acceptance/stage-06/6a/evidence/index.json)
- 独立 Reviewer 批准 G-04 的夹具绑定。研判及权限驱动单独登记其 10 项、2 项未完成断言和退出码 2。受管 JVM 的单一固定收据故障不能覆盖不同研判及审批故障。 [独立审查](acceptance/stage-06/6a/execution-binding-review.md) · [批准记录](acceptance/stage-06/execution-binding-reviews.json)
- 七项设备兼容调整已记录有限批准及逐路径前后摘要。可信匹配器与冻结变更校验均拒绝，修订未应用，原始第一层契约、开工时间和受保护文件保留。状态为 **6A 收尾部分完成，建议暂不进入 6B**。 [有限变更记录](acceptance/stage-06/6a/claim-audit-amendment-01.json)

### 6A 条件式检查点与 6B 开工

2026-12-02 09:36:05 +08:00 独立 Reviewer 确认 12 项剩余断言已通过实际业务验证，6A 正式执行绑定保持 PARTIAL。后端 209 项、前端 86 项、生产构建及可信门禁 101 项均通过。依负责人授权进入 6B。第二层冻结前关闭设备审计兼容、故障专项及剩余自动执行绑定。 [独立审查](acceptance/stage-06/6a/execution-binding-review.md) · [遗留清单](acceptance/stage-06/pending-acceptance-bindings.md)

### 6B 工作台实施检查点

工作台实施提交 `2ed7ec707d581f192baec434f24b4042a1262ab9` 已在开发分支完成。后端 212 项、前端 90 项、生产构建、格式、架构和 101 项可信门禁测试通过。独立 Reviewer 于 2026-12-02 10:10:24 +08:00 核实真实浏览器复跑。正式浏览器与共享累计证明绑定保持 PARTIAL，后续综合场景仍属 6C。 [实施成果](acceptance/stage-06/6b/implementation.md) · [独立审查](acceptance/stage-06/6b/execution-binding-review.md) · [遗留清单](acceptance/stage-06/pending-acceptance-bindings.md)

### 6C 综合业务实施检查点

6B 收尾提交 `635c5e880701d5236a1dbae376724f615fe00dbc` 修复操作员候选存在性差异和目标完成拒绝显示问题。2026-12-02 10:33:24 +08:00 独立 Reviewer 确认满足负责人授权条件，实际进入 6C。 [6B 补验](acceptance/stage-06/6b/execution-binding-review.md)

6C 最终业务实施提交为 `5474e86bf342868ad7695e98d1bba7426c781e08`。设备同基线干预分支为 T3/v6，C 恢复运行，未干预分支为 T3/v4，C 停止。浏览器、同 SQLite 双 JVM 恢复和历史银行兼容通过。后端 212 项、前端 91 项、归档累计 110 项、可信门禁 101 项均通过，生产构建、格式及架构检查通过。正式绑定保持 PARTIAL，等待负责人批准集中关闭遗留项。 [6C 实施报告](acceptance/stage-06/6c/implementation.md) · [独立业务验证](acceptance/stage-06/6c/independent-business-review.md) · [验收前遗留](acceptance/stage-06/pending-acceptance-bindings.md)

### 第六阶段正式验收前集中收尾

状态 **BLOCKED，第二层草案待补齐**。在原业务基线和第一层冻结之上形成门禁提案 `ed35b19749501f10d2b6d6883046d8cec8bf0aa3`。本轮独立批准两条夹具摘要。后端 212 项、前端 91 项、原样累计 110 项、门禁 105 项通过，生产构建、格式、架构与 34 次隔离 CLI 核验完成。真实设备复跑确认冻结审批事件和数量存在超出七项领取兼容的差额。独立多故障受管采集、两组 12 项断言、浏览器及历史类型化绑定仍待关闭。第二层核对草案 SHA-256 为 `966c42364831e4707c71bf316e59352ecd4e200058f6babf84ab437161049f9d`。 [集中收尾报告](acceptance/stage-06/finalization/report.md) · [独立复核](acceptance/stage-06/finalization/independent-review.md) · [门禁迁移提案](acceptance/stage-06/finalization/trusted-migration.proposal.json)

#### 正式验收阻塞裁决与补验

独立复核确认设备审批日志、两次 T1 查询与 Master 两阶段任务均具有可追溯业务含义。七条冻结断言的限定修订统一待负责人批准。REQUEST 准备执行提交 `f6774146872415ad112eb7645db86a8706ce1ccd` 接入调度、三处队列故障、研判/Action 恢复和三种审批决定的实证。Reviewer 独立批准三个物理槽位，18 个 JUnit 方法通过，整个 REQUEST 退出 2。REQUEST 六项、AUTHORITY 两项及受管恢复、完整浏览器和历史类型化执行仍待完成。可信工具维持 `ed35b19749501f10d2b6d6883046d8cec8bf0aa3`，真实 Git 结构预检通过，正式迁移待独立批准。最新第二层核对草案 SHA-256 为 `62e54e96492f8aed9618b0880ccd4779656bc1cb63b17ff1fcab9dcb5dcc85ab`。整体维持 **BLOCKED**。 [裁决清单](acceptance/stage-06/finalization/device-event-adjudication.proposal.json) · [集中收尾报告](acceptance/stage-06/finalization/report.md)

#### 七项有限修订批准后的连续收尾

负责人批准的七项设备事件修订已过独立逐字段核对。原第一层冻结文件、历史批准和实际开工时间保留。独立复跑已完成 REQUEST 的 16 项及 AUTHORITY 的 4 项冻结断言，S6-18 三处真正故障和同场景对照已有受管类型化证据。新可信候选 `0c70f5bce3fa69ab3a42261175b00db91013a377` 完成原始 Git 字节的 34 次隔离 CLI 核验。五个 T3 场景在原 Worker 与恢复规则顺序及额外评价事件上仍需裁决，完整受管恢复和浏览器正式绑定继续阻塞。 [本轮报告](acceptance/stage-06/finalization/report.md) · [新迁移材料](acceptance/stage-06/finalization/trusted-migration.proposal-02.json)

历史 36 项冻结证明、110 项原样累计及 4 项补充测试已在准备提交 `98ce949915325b9adff4983eadfde80631bdf99e` 实跑通过并获独立路径批准。当前后端 214 项、前端 91 项、门禁 110 项及构建、格式和架构检查通过。最新第二层核对草案 SHA-256 为 `915bce6e78d5d60fcaa6220d294570a0ce0a882e89f5edf4675f29ebafc0ff56`。状态 **BLOCKED**。 [独立复核](acceptance/stage-06/finalization/independent-review.md) · [实测证据](acceptance/stage-06/finalization/evidence/index.json)

#### 剩余差异裁决与最终收尾

第六阶段保持 **BLOCKED**。五项获批 T3 修订已进入核对草案，保留原第一层、开工时间和原始失败；真实 Chromium 核对冻结规则名称、独立目标状态及授权对象名称，独立批准七条选择器。18 个工作台窗口通过各自受管核验，余 28 个和设备完整场景待绑定。S6-18～21 的八条受管证明通过，恢复夹具路径已获批。全量恢复 12 条仍退出 2，E2E-O 与 S6-38 各两条待完成。 [本轮独立复核](acceptance/stage-06/finalization/owner-closeout-independent-review.md) · [本轮实证](acceptance/stage-06/finalization/evidence/index.json)

`0c70f5bce3fa69ab3a42261175b00db91013a377` 已按实际仓库外记录登记。后继兼容工具 `765aab0c495d0f27be3e922d81f5ab8e9d3af625` 需按流程另行登记。后端常规 215 项及隔离含旧提案 216 项、前端 94 项、门禁 111 项均通过。第二层核对草案摘要 `d320502204a79111252e5490708f08399ef59666e5302cd2dade48af7e1adfe2`，保留 154 项检查、151 项适用和 3 项不适用、358 条验证关联及 65 个场景变体。 [集中收尾](acceptance/stage-06/finalization/report.md) · [遗留与信任边界](acceptance/stage-06/pending-acceptance-bindings.md)

#### 最终执行绑定与可信登记

第六阶段保持 **BLOCKED**。负责人本轮批准的 `765aab0c495d0f27be3e922d81f5ab8e9d3af625` 已真实登记至独立仓外位置并复核全部 18 个保护文件。后继工具 `f8ac9272541f02c22723c261842bef182a02de40` 待单独登记。独立批准四个物理槽后，44/44 个适用验证定义的静态预检通过。工作台分组 44/46，单一真实 Chromium 执行 44 个、严格通过 40 个。设备执行 14 个、通过 12 个，两个同基线分支保留实际事件差异。受管恢复已绑定 8/12，E2E-O 与 S6-38 四条缺同次 Chrome 双 JVM 取证。后端 215 项、前端 94 项、门禁 118 项通过，Spotless、架构检查和生产构建通过。第二层核对草案 SHA-256 为 `693e2d41eaf61faa171d3bcfa3addd677b02ffd66af10799d9f9931e07a2f2c8`。[集中收尾](acceptance/stage-06/finalization/report.md) · [独立审查](acceptance/stage-06/finalization/final-execution-independent-review.md) · [遗留绑定](acceptance/stage-06/pending-acceptance-bindings.md)

#### 第六阶段验收机制收敛

第六阶段仍为 **BLOCKED**。执行映射已逐项独立核对 123 项 A、28 项 B 和 3 项原批准不适用。工作台四项单会话对账、设备两项同基线分支、E2E-O 与 S6-38 四项同 Chrome 跨 JVM 恢复及迟到 Action 实际证据均已复验。两个冻结空图窗口仍缺真实合格运行。后端 216 项、前端 94 项、已登记门禁 111 项及隔离生产构建通过。原工具恢复提交 `e9a3680654a4a1047df1c53a128087da859ef68d`，独立原门禁退出 2，`nextStageAllowed=false`。[准备结论](acceptance/stage-06/finalization/revised-acceptance-readiness.md) · [修订草案与摘要](acceptance/stage-06/finalization/revised-acceptance.bundle.sha256)

#### 第六阶段空图补充与修订验收准备

**READY_FOR_REVISED_ACCEPTANCE_FREEZE**。两项原冻结空图窗口均经真实 Chromium、HTTP、SSE、DOM 和 SQLite 独立复验。业务准备提交 `a09f5284e6a1021864ac866e9accf38329d1557f`，修订草案 SHA-256 `fc990338676312558ecd74edfd2256f830f33fa09ac1601f37ce52951dea8d73`。后端 218 项、前端 97 项、历史 110 项、可信门禁 111 项和生产构建通过。保留原门禁 BLOCKED、退出 2 和 `nextStageAllowed=false`。进入负责人冻结审批前的准备节点。 [修订执行计划](acceptance/stage-06/finalization/revised-acceptance.draft.json) · [独立准备结论](acceptance/stage-06/finalization/revised-acceptance-readiness.md)

#### 第六阶段修订验收正式冻结

**READY_FOR_FORMAL_REVIEW**。负责人正式批准 A/B 双轨和第一次独立验收登记。修订第二层冻结提交 `63a575bb015af80134cb2979f6bd3532823adbe1`，正式契约 SHA-256 `a1e7bf08177fa11bebfa509f3093156706b54336130aeae468d326741edc8ba3`。正式候选 `42d4ac9218f1a16a832adc460f6266c5cb8c93b9` 与已通过准备验证的业务树一致。原自动门禁登记预检实际 BLOCKED、退出 2、`nextStageAllowed=false`。由独立 AI Session 执行全部 151 项适用检查，再由负责人作准入决定。[验收交接](acceptance/stage-06/development.md) · [候选登记](acceptance/stage-06/candidate.json)

#### 第六阶段正式准入与结项

第六阶段已完成，负责人正式准入 **APPROVED**。正式候选 `42d4ac9218f1a16a832adc460f6266c5cb8c93b9` 第一次独立验收的补充执行为 **PASSED**。151 项适用全部通过，A 类 123/123、B 类 28/28，3 项原批准不适用，36 项首轮阻塞全部关闭。原自动 Stage Gate 独立保留 **BLOCKED**、退出 2、`nextStageAllowed=false`。两轮报告及 1,926 份证据已核对并归档。第七阶段待另行批准开工。 [结项报告](review/stage-06/closeout/README.md) · [负责人批准](review/stage-06/closeout/owner-admission.json) · [补充验收](acceptance/stage-06/attempt-01/supplement-01/review.md)

结项提交 `151dd5e41995d2de94bae71ccfd180d05b09111b` 已快进合并至 `main`。合并回归后端 217 项，加入冻结迟到 Action 夹具后 218 项。前端 97 项、生产构建、Spotless、架构、门禁 111 项、历史原样 110 项及历史类型化证明 36 项均通过。Git 树对账确认正式候选的业务代码、工程脚本及独立夹具未发生变化。 [集成回归](review/stage-06/closeout/integration-results.json)

## Stage 6.1 推演工作台

- 6.1A 获批启动，开工前已冻结 [业务验收清单](acceptance/stage-06-1/check-manifest.json)。批准登记 2026-12-03T16:40:41.4828456+08:00，冻结 2026-12-03T16:41:44.199214+08:00。
- 开发基线 be4600154e0345b4a0545a147429518c673cb845，冻结清单 SHA-256 986d61673928e8072f85e8501c7bb35d0330999226a7a39f41fa718bc34c7c97。保留 27 项专项必验及前六阶段累计回归。
- 分支 feat/stage-06-1-simulation-workbench。6.1A 完成后由负责人实际操作确认，再决定继续 B/C。
- 6.1A 实施提交 15a35471b31dbe6b8a67f494c727c778bdc93b9c，检查点状态 READY_FOR_OWNER_UI_REVIEW。
- 后端 217 项、前端 103 项、格式、架构及生产构建通过。实际 Chromium 两种桌面尺寸、历史回放及同库跨 JVM 重连已验证。
- [6.1A 实施及视觉确认材料](acceptance/stage-06-1/6.1a/implementation.md)。等待负责人实际操作及确认后进入 B/C。

### 6.1B 研判证据可视化

- 负责人确认 6.1A 界面并授权 6.1B，见 [补充批准](acceptance/stage-06-1/6.1b/owner-supplement.json)。
- 实施提交 54c6db535e27b6a80e712b469339c5b64ae453ab。后端 219 项、前端 106 项及格式、架构、构建通过。
- 三个实际研判场景及 Chromium 操作证据见 [6.1B 实施报告](acceptance/stage-06-1/6.1b/implementation.md)。等待负责人确认检查点及 6.1C 开工。

### 6.1C 演化推演与方案比较

- 负责人确认 6.1B 并授权 6.1C，见 [补充批准](acceptance/stage-06-1/6.1c/owner-supplement.json)。原 27 项业务验收标准及前六阶段累计回归映射沿用原冻结版本。
- 实施提交 e1df2a9125bbd75c86450ee56ac1b41a78ba7cb9。完成多轨时间线、真实因果与历史快照、知识候选和审批、授权人工 Action、历史切点分支及当前态双图比较。
- 设备通过实际 Chromium 同切点验证，干预分支 T3/v6 恢复 C，对照分支 T3/v4 的 C 仍停止，E 保持 UP。同一 Chromium 页面跨两个 JVM 重开原 SQLite，并继续保持历史游标，激活 Action 只提交一次。
- 后端 220 项、前端 111 项、历史原样累计 110 项和类型化证明 36 项通过，生产构建、Spotless 及架构检查通过。
- 检查点 **READY_FOR_OWNER_UI_REVIEW**。等待负责人实际操作确认完整工作台，随后统一准备正式独立验收。 [实施报告](acceptance/stage-06-1/6.1c/implementation.md) · [证据索引](acceptance/stage-06-1/6.1c/evidence/index.json)

### Stage 6.1 负责人最终界面复核

- 实施提交 `7e2fc30eb2325386e1cb413dcf784abb417ab098`。完成对象状态外圈、双图实际属性摘要、审批和干预面板收拢、时间线高度调整，以及与深色工作区协调的标题。原冻结清单 SHA-256 沿用。
- Chromium 复测设备 T0/v1 和 T1/v2、候选和已导入对象、一次性授权 Action 从 T1/v3 到 T1/v4、T3 分支比较、三类 6.1B 研判及原页面兼容。
- 前端 116 项、后端 220 项、生产构建、Spotless 和架构检查通过。保留负责人可直接操作的演示，等待最终确认。[实施报告](acceptance/stage-06-1/ui-polish/implementation.md)

### Stage 6.1 第一次正式独立验收交接

**READY_FOR_FORMAL_REVIEW**。负责人明确确认最终优化版 `cce014569acb674244051af8540f7921b326c92c`。候选 `e8cc2eda2b0dcd930bee1f616e47a8a34075951f` 相对该交付仅增加交接输入文档，业务代码及正式执行范围完全一致。冻结 SHA-256 仍为 `986d61673928e8072f85e8501c7bb35d0330999226a7a39f41fa718bc34c7c97`，27 项及全部累计回归映射保留。

候选干净检出后实跑后端 220 项、前端 116 项、历史原样 110 项、历史类型化 36 项，锁定安装、生产构建、Spotless 和架构检查通过。交由独立 AI Session 执行第一次正式验收。[正式交接](acceptance/stage-06-1/review-handoff.md) · [候选登记](acceptance/stage-06-1/candidate.json)

### Stage 6.1 正式准入与结项

Stage 6.1 正式独立验收 **PASSED**，负责人准入 **APPROVED**。正式候选 `e8cc2eda2b0dcd930bee1f616e47a8a34075951f`，开发基线 `be4600154e0345b4a0545a147429518c673cb845`。专项 27/27、累计适用 151/151、3 项原批准不适用、358 条验证关联及 65 项冻结变体均核对，无开放重大缺陷。负责人于 2026-12-07 17:08:43（UTC+08:00）完成 S61-G03 四态双视口视觉及交互确认。正式准入批准于本机 2026-12-07 17:18:03.8942022（UTC+08:00）登记。

首轮 BLOCKED 和补充报告原样保留。私有归档完成 1,760 份原始证据和 2 份确认记录的逐项 SHA-256 核对。采用专项独立验收和负责人准入机制。第六阶段原自动 Stage Gate 为 BLOCKED、退出 2、`nextStageAllowed=false`。第七阶段开工待另行批准。 [结项报告](review/stage-06-1/closeout/README.md) · [负责人准入](review/stage-06-1/closeout/owner-admission.json) · [最终验收](acceptance/stage-06-1/attempt-01/supplement-01/final-confirmation/review.md) · [归档索引](review/stage-06-1/closeout/archive-index.json)

专项分支快进合并后的集成验证通过。测试提交 `65761f48466277931a83d8ff9e7b3b78b72af580` 与正式候选的业务代码、测试、依赖、迁移及夹具一致。Maven 220 项、Vitest 116 项、原样历史 110 项、类型化证明 36 项、Spotless、架构检查、生产构建及真实 Chromium 业务回归均通过。 [集成结果](review/stage-06-1/closeout/integration-results.json)

## Stage 7 面向业务的智能研判、推演评价与决策支持

**READY_FOR_KICKOFF_APPROVAL**。开发分支 `feat/stage-07-business-evaluation`，实测基线 `32ef4959c30c60f8c7fc75f493572ea2f32b118e`，同步核对 GitHub main。两份 V4.0 指南及阶段设计已按 Git 原字节登记摘要。后端 220、前端 116、历史原样 110、类型化历史 36 项通过；Spotless、架构、锁定安装及生产构建通过。

草案包含 G-01～13、S7-01～25 和 S7-C01～06，继承 154 项历史检查（适用 151、原批准不适用 3）、358 条关联、65 个冻结变体及 Stage 6.1 的 27 项专项。草案 SHA-256 `3311ecd6d2f1cbbd881d3230c292cb8c28f6dc21eac62832a8e3d1498c659bcc`。建议 7A → 7B → 7D、7C 延期，真实 LLM 联调的配置、预算和准入适用性待批准。正式冻结和 7A 开工授权尚待负责人。 [开工准备](acceptance/stage-07/kickoff-plan.md) · [基线](acceptance/stage-07/baseline.json) · [验收草案](acceptance/stage-07/check-manifest.draft.json) · [累计映射](acceptance/stage-07/cumulative-regression-map.json)

### Stage 7 业务验收冻结与 7A 开工

负责人 APPROVED，7A 允许开工。实际批准登记 2026-12-08T15:47:09.5653569+08:00，冻结 2026-12-08T15:49:06.675937+08:00，清单 SHA-256 8d849f0be40b3494882c8595958d33d44ccee6d76f75b0fc83b1772700199d37。7C 延期，真实外部服务未获调用授权，7B 待 7A 负责人确认。 [正式冻结](acceptance/stage-07/check-manifest.json) · [批准记录](acceptance/stage-07/owner-approval.json)

### Stage 7A 实施检查点

**READY_FOR_7A_OWNER_REVIEW**。实施提交 `510e0591af30883dec43965e711bd47f08946bc5`。已完成业务目标确认、指标修订、确定性聚合、影响时间、依据与工作台呈现。后端 224、前端 117、历史 110/36 项、格式、架构、构建和真实 Chromium 通过。等待负责人实际体验后决定 7B。 [实施报告](acceptance/stage-07/7a/implementation.md) · [证据索引](acceptance/stage-07/7a/evidence-index.json)


### Stage 7A 自然语言业务目标调整

**READY_FOR_7A_OWNER_REVIEW**。实施提交 `20a3f89d0218357d35ebdd10b86a19387fe82896`。原场景创建入口支持目标生成、业务澄清、确认及按修订创建运行。设备恢复、信息路径、传播干预澄清及银行分币种实测完成。高级评价配置和既有场景兼容。后端 230 项、前端 119 项、原样历史 110 项、类型化历史 36 项、Spotless、架构、生产构建及 Chromium 通过。外部真实服务费用为零。等待负责人查看 7A 界面后决定 7B。 [实施与体验说明](acceptance/stage-07/7a/natural-language-adjustment.md) · [实测证据](acceptance/stage-07/7a/natural-language-evidence-index.json)


### Stage 7A 先研判再评价的入口调整

实施提交 `4f5a789fc564fc96b1a204c985c3fc9e9d80a64e`。查找替代办法时只澄清故障对象，保留原问题和补充信息，可继续创建研判场景；已有明确方案时仍按原评价流程确认。真实 Chromium 已验证在同一表单补充故障对象并完成保存，实际评价修订为 0。后端 231 项、前端 120 项、Spotless 和生产构建通过。Stage 7A 继续等待负责人界面复核。


### Stage 7A 设备故障处理方案发现

**READY_FOR_7A_OWNER_REVIEW**。实施提交 `1a8768ea5820c4b1388bfe4ffd74d80c5a641fbf`。自然语言目标只需指明故障对象，Master 与 QUERY Worker 在当前授权图谱核对状态、依赖、替代关系及候选可用性。普通关联查询的证据不足以完成目标。实际 Chromium 闭环与独立 ECA 对照已通过，后端 234 项、前端 120 项、历史原样 110 项及类型化证明 36 项通过。第七阶段业务验收标准沿用原冻结版本。 [实施说明与体验入口](acceptance/stage-07/7a/replacement-discovery.md) · [实测证据](acceptance/stage-07/7a/replacement-evidence-index.json)


Stage 7A 界面复核补充。候选设备及关系在实际替代查询返回时才显示，历史回放按查询事件重建画布。实施提交 `9925043e56f407a5d96383ec7453fdf32e139711`。前端 121 项、生产构建与真实 Chromium 查询前后核对通过。 [截图及观测](acceptance/stage-07/7a/evidence/replacement-reveal/observations.json)

### Stage 7B 实施检查点

**READY_FOR_7B_OWNER_REVIEW**。7A 检查点经负责人确认后，7B 已完成候选证据核验、人工确认建支、真实干预和同基线确定性比较。实施提交 `7dd1430aa4e629824502127007fbce9b54fa2227`。设备共同 T1/v3 后在 T3 观察，干预支流程 C 恢复，对照支仍停机。传播 T4 的对照、控制 A、控制 B 实测影响对象数为 4、1、4。失败、未执行及知识、规则、契约、时点和授权不一致的方案排除在效果排名之外。设备实测跨双 JVM 同库重试保持唯一干预。后端 236 项、前端 123 项、原样历史 110 项及类型化证明 36 项通过，Spotless、架构、构建及真实 Chromium 通过。等待负责人界面确认后再进入 7D。 [实施报告与体验入口](acceptance/stage-07/7b/implementation.md) · [证据索引](acceptance/stage-07/7b/evidence-index.json)

### Stage 7D 实施检查点

**READY_FOR_7D_OWNER_REVIEW**。负责人已确认 7B，并授权实施 7D。实施提交 `c9b698e4ce0e725149fdad99c895c011a3c2e900`。工作台支持权威业务事实、确定性报告、业务和技术视角、横向指标表及可定位的历史证据。设备、传播、路径、银行四景使用实际 GASS 运行验证。设备父运行在 T1 的原研判与后续分支 T3 的已验证结果分别保留。撤权、兄弟分支权限、实际 SSE 与 SQLite 对账、迟到响应、无业务写入通过开发验证。后端 238 项、前端 125 项、原样历史 110 项及类型化证明 36 项通过，Spotless、架构、生产构建和两种视口真实 Chromium 通过。采用确定性报告，真实服务联调和 S7-25 正式签认仍按原批准办理。 [实施及操作](acceptance/stage-07/7d/implementation.md) · [四景报告摘录](acceptance/stage-07/7d/business-examples.md) · [证据索引](acceptance/stage-07/7d/evidence-index.json)

### Stage 7D 最终业务报告表达

**READY_FOR_7D_OWNER_REVIEW**。实施提交 `b2e110e20bfb7f2d39eb4f4d80130231051e1662`。设备报告首屏展示实际措施、对照状态和干预后剩余故障，继续保留原历史候选结论。传播比较直接显示实际减少数量、比例和 C 到 D 的因果引用。路径报告回答最高人数及并列情况，银行以业务金额分币种展示两端记账核对。真实 Chromium 四景、历史回放及技术证据验证通过，后端 7 项和前端 27 项定向测试、Spotless、生产构建通过。等待负责人最终确认和正式交接授权。 [复核说明与演示入口](acceptance/stage-07/7d/final-expression/README.md) · [实际浏览器文本](acceptance/stage-07/7d/final-expression/evidence/browser-observations.json) · [证据索引](acceptance/stage-07/7d/final-expression/evidence-index.json)

### Stage 7 正式独立验收交接

**READY_FOR_FORMAL_REVIEW**。负责人已确认 7D 开发检查点并授权交接。正式候选 `5ddf92432a1ea10c2128a144bdf614084f45d123`，含最终表达优化及归档。在干净的候选隔离检出复跑后端 238 项、前端 129 项、原样历史 110 项和类型化证明 36 项，全部通过。锁定安装、Spotless、架构、生产构建、实际自然语言及四景业务、权限与真实 Chromium 双视口验证通过。冻结摘要及仓库外开工批准原件已核对。正式独立验收与 S7-25 负责人签认待独立 Session 执行。 [候选登记](acceptance/stage-07/candidate.json) · [交接报告](acceptance/stage-07/review-handoff.md) · [正式执行计划](acceptance/stage-07/formal-execution-plan.md) · [原始证据索引](acceptance/stage-07/final-selftest-evidence.json)

### Stage 7 第一次验收缺陷修复

**READY_FOR_REVIEW_ATTEMPT_02**。保留首轮 BLOCKED、补充执行、最终 FAILED 和原 S7-25 签认。STAGE07-001 对应 G-09 与 S7-23，已在原候选复现。独立评价面板现按同运行授权变更作废旧指标和在途响应，并保持历史坐标。修复及第二次验收候选为 `d6422a98651239c6b03b037f2f394266e0088803`。干净候选实测后端 238 项、前端 131 项、原样历史 110 项、类型化证明 36 项通过，锁定依赖、Spotless、架构检查和生产构建通过。实际 Chromium 同页原反例、兄弟分支和报告／比较／图谱证据对照通过。等待独立 Reviewer 复核缺陷及确认后续 S7-25 复核范围。 [候选登记](acceptance/stage-07/candidate.json) · [修复与交接](acceptance/stage-07/repair-01/review-handoff.md) · [证据索引](acceptance/stage-07/repair-01/evidence-index.json)

### Stage 7 正式准入与结项

**APPROVED**。第二次正式独立验收通过候选 `d6422a98651239c6b03b037f2f394266e0088803`。38/38 项适用必验、151/151 项累计适用检查、355/355 条适用历史关联、65 个冻结变体及 Stage 6.1 回归 27/27 通过。6 项 7C 条件检查及 3 项历史条件检查按原批准不适用。STAGE07-001 正式关闭，S7-25 和 S61-G03 负责人签认通过。7A、7B、7D 正式完成，后续开工未授权。 [结项报告](review/stage-07/closeout/README.md) · [准入记录](review/stage-07/closeout/owner-admission.json) · [证据归档](review/stage-07/closeout/archive-index.json)

## 2026-12-14 设备故障首批场景专项

产品候选 `1fc773b82eb5c56de1bee20663f442bc41ccd779`，基线 `02ef7a901acd876e41ec67010b878b8bdd80aa02`。已实施独立推演配置、冻结初态、业务连续性模板和多画布，完成开发自测。见 [开发报告](acceptance/scenario-01/development-report.md) 和 [复测命令](acceptance/scenario-01/commands.md)。动态授权与 SVG 测试覆盖边界见报告。等待另一会话独立验收及负责人签认，未获正式准入，未发布。

## 2026-12-14 场景专项 01 独立复验通过，待负责人签认

首轮、第二轮 FAILED，第三轮独立复验 PASSED。原始候选 `c0274e8d4591f8e61bf37a6657053d9fbec444c0`，GitHub 产品提交 `45a6113adc84e3f55cc636725a05232a91424b7e`。Git 树一致，保留冻结输入和历史结论。累计 10 项缺陷已通过独立复验。后端 252、前端 147、历史 110 + 4 + 36 及受影响的阶段七业务均通过。详见[开发修复、实测坐标及独立证据摘要](acceptance/scenario-01/repair-report.md)。尚未签认或合并 main。

## 2026-12-14 场景专项 01 正式准入 APPROVED

第三轮独立复验 PASSED 后，负责人明确批准本批正式准入、合并并推送 main。通过候选对应 GitHub 产品提交 `45a6113adc84e3f55cc636725a05232a91424b7e`，交付提交 `d322b2fbca628c23d65a01769040c945b0a01383`。见[正式准入记录](review/scenario-01/closeout/README.md)。本次授权仅限本批。

### 2026-12-14 · 场景专项 02 开发交接

负责人批准后一次冻结。开发候选 `ac94599052d81ff94d8416ed9b45df8ab77e4ad9`，开发分支 `feat/scenario-02-resource-dispatch`。正序及逆序 verify 各 277 项，Vitest 148 项，原样 110、补充 4、类型化 36 项。完成 V3、跨厂印务、同版本撤权及受影响回归实测。[开发报告与独立验收交接](acceptance/scenario-02/delivery.md)。待另一 Work 独立验收、负责人体验和准入。main 不变。

### 2026-12-14 · 场景专项 02 自主调配补充

[交接与证据](acceptance/scenario-02/autonomy/README.md) · 开发候选 `4686f18c3ee6e40754f58ddc6a709bc37a45ea51`。新建 V3 默认自主，人工比较、自然演化可切换。实跑 T2 自主预留 D3，T242 复核 C 恢复，T602 综合损失 9000 元。后端正序及逆序 verify 各 285 项、前端 149 项、历史原样 110 项及 4 项辅助、类型化 36 项通过。浏览器崩溃后同构建重跑通过。开发自测，等待独立验收与准入，main 未修改。
