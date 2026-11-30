# 第五阶段开发进展

第五阶段已完成。第五次独立验收通过 `bc16eafe3e8a058310689cff88786e1fb55ab979`，100 项适用必验及 47 条冻结命令全部通过。三项重大缺陷已关闭，Stage Gate 退出 `0`，`nextStageAllowed=true`。真实业务 MCP 按原批准为不适用。[第五次验收](attempt-05/review.md) · [门禁](attempt-05/gate-report.json) · [阶段总结](summary.md)

## 实施范围

- 从已批准的草案冻结输入。基线 `2aa1f0b2344393304ca966b64f42669658ea12dd`，批准接收记录为 `2026-11-27T11:37:10.3187195+08:00`，冻结为 `2026-11-27T11:37:46.218553+08:00`。固定清单 SHA-256 为 `4a9da357bc353a32c41635f86b7dad51f767106b2380d39905728bcb4e71fbad`。
- 增加独立 Mock、MCP Streamable HTTP adapter、结构化覆盖范围、本体映射、跨源身份区分、FILL_MISSING 和 V14 候选/导入收据。默认无真实外部服务配置。
- 登录操作人按冻结策略从已登记 Provider 查询并确认服务端候选。网络调用在运行锁和数据库写事务之外，确认时复验发起人、运行、图谱版本、生命周期、摘要及预算。
- 导入原子提交快照、身份、来源和 `WORLD_EXPANDED`；数据扩展不生成模拟业务事件或 ECA 待办，不推进时钟、不消耗模拟业务变化预算。回放按原事件序号读取，历史 Fork 继承相应数据与收据；金融指标分币种区分导入增量和动作增量。
- 第五阶段门禁已接入。新增必验专项命令、保留四阶段前置验证，条件项依据冻结范围检查是否需要真实只读 MCP 联调。

## 本轮验证

| 验证 | 命令 | 结果 |
|---|---|---|
| 后端全量 | `mvn.cmd -B -o -s <本机设置> test` | 142 项通过，退出 0，无失败、错误或跳过 |
| 格式 | `mvn.cmd -B -o -s <本机设置> -pl app,bootstart spotless:apply spotless:check` | 退出 0 |
| 前端全量 | `pnpm.cmd test` | 14 个文件、86 项通过，退出 0 |
| 生产构建 | `pnpm.cmd build --outDir <临时目录>` | 退出 0，Vite 保留 Comparison 分块体积提示 |
| 门禁单测 | `python -m unittest discover -s scripts/acceptance -p test_stage_gate.py` | 37 项通过，退出 0 |

`KnowledgeExpansionTest` 验证固定 Mock、合法合并、保留旧余额与失效关系、隔离外部身份和拒绝非法批次。`KnowledgeMcpTest` 使用本地回环协议服务验证工具白名单、实际结构化请求、重定向与响应限额。`KnowledgeRuntimeTest` 验证候选约束、幂等、持久化故障回滚、历史分支、业务计时和银行评价。`WorldCatalogMigrationTest` 保留既有 V12→V13 断言并验证 V13→V14 不改写快照与规则字段。

## 角色授权和覆盖修订

- 使用冻结数据源策略为指定新导入对象授予指定角色读取权，另行配置本地 Action 访问。导入收据保存两类授权。委派仍与父角色和显式任务范围相交。通过运行能力查询、真实银行 Action 提交和历史分支验证授权边界。
- 缓存加入覆盖修订。当前查询、文字目标完成记录和研判复用检查运行、图谱版本及覆盖修订。即使图谱版本未变，新的覆盖记录也使旧查询证据失效。局部完备与外部全图未知独立表达。
- 后端全量 145 项通过，前端 86 项通过，门禁单测 37 项通过，Spotless 和生产构建退出 0。新增测试验证显式任务范围保持、只读角色不能提交原有 Action、明确获准的角色能执行本地 Action，以及同图谱版本不同覆盖修订和分支间的查询证据隔离。

- 本机日志 gass-stage05-permission-full.log 的 SHA-256 为 0a6ae55ad75991883004988e72ba41e093f05295ebe15aebb000ce390607ffe2。
- 本机日志 gass-stage05-permission-spotless.log 的 SHA-256 为 7f5c6bc222d1d61fe6779e250612e2e41f8d92db8858aa4c931c742ac480c690。

## 开发完成

- V15 将 QUERY Worker 候选绑定到当前活跃任务、角色、父角色、图谱与覆盖修订。Provider I/O 返回后复验租约和版本。候选只保留授权投影。显式窄范围不取得新对象。
- Worker 仅提交申请。操作人从服务端预览后确认或拒绝，候选过期和授权变更会使申请失效。有效审批等待保留原逻辑时点。
- 持久撤销同时收回外部对象的读权和本地 Action 授权。重导入保持撤销，历史分支按事件序号恢复授权。字段级来源接口区分冻结的外部事实和本地模拟写入。
- 固定 Mock 与本地真实 MCP 协议服务自测通过。按冻结条件，真实业务 MCP 联调及外部 LLM 保持禁用。第五阶段 Stage Gate 等待独立 Reviewer 的结果和证据。

## 最终自测和累计回归

| 验证 | 实际命令或方法 | 结果 |
|---|---|---|
| 后端全量、格式、打包 | Maven reactor test，Spotless apply/check，另完成后端 package | 测试 151 项，无失败、错误、跳过。全部退出 0 |
| 前端及生产构建 | pnpm test 与 pnpm build --outDir <临时目录> | 86 项，14 文件。全部退出 0，保留已有 Vite 分块提示 |
| 门禁单测 | python -m unittest discover -s scripts/acceptance -p test_stage_gate.py | 37 项，全部通过 |
| 第一至第四阶段专项 | 在临时副本校验原夹具 SHA-256 后复用 16 个 Reviewer 测试套件，执行 Maven -Dtest=Reviewer*Test | 47 项通过，无跳过。另执行原图谱、证据和并发夹具 |
| 旧 HTTP 与生产 UI | 复用旧银行/泄密 HTTP、SSE、Fork、回放和 Chrome 生产构建夹具 | 归一化后零差异，生产 UI 回归通过 |
| 历史数据 | 只读备份 V9、V10、V12、V13，使用打包候选迁移至 V15 后回放 | 每版 3 条历史运行，零差异 |
| STAGE02-001、STAGE02-002 | 原银行模板与运行边界测试、授权修复夹具、任务来源投影及导入后分币种真实转账 | 合法转账、精度与守恒通过，派生交易、窄范围和缓存隔离通过 |
| STAGE03-001 与第四阶段 ECA | 复用原 SQLite 故障、暂停、审计、任务与规则进程恢复夹具，用生产 jar 启动独立 JVM | 原轮次与逻辑时点保留，Action 持久收据无重复，T0/T1/T2 规则恢复通过 |
| 第五阶段真实进程验证 | python scripts/verify_knowledge_restart.py --jar <后端包> --evidence-dir <隔离目录> --legacy-smoke | 本地 MCP 搜索和导入后强制结束 JVM 并关闭 Provider。重启后原收据、来源、回放、分支及范围可复验 |
| 导入隔离 | KnowledgeTaskGatewayTest、KnowledgeRuntimeTest、ObjectiveGraphQueryTest、RulePropagationIntegrationTest 等 | 无锁等候、取消、跨任务审批、越权、原子回滚、无业务时钟推进、故障设备导入不触发 ECA、真实故障仍传播 |

上表是开发自测记录。独立验收仍需按冻结清单逐项绑定候选证据，运行第五阶段 Stage Gate。

### 关键本机证据 SHA-256

| 本机路径 | SHA-256 |
|---|---|
| D:/temp/gass-stage05-final-backend.log | 3b15a91dec3f9b499e5d719b10504a3b7a8ab45ce83513b49648c5e7725c8632 |
| D:/temp/gass-stage05-final-format.log | d484c5778d12106116be79286ae870147d2e3a90dcf1e449b01e2d105c34ae83 |
| D:/temp/gass-stage05-candidate-frontend.log | a4568475c5568508a0e15eb8669e10283161feec9a1654a900b21ea5bda67199 |
| D:/temp/gass-stage05-candidate-gate.log | c6bb43a0346ba9b9ca35e3fe22ff150548a520bb84b3f2358c7679d9f9da4729 |
| D:/temp/gass-stage05-cumulative-7a2bdk6m/cumulative-final.log | c919a3201cf9ed73539bc7f5c5469820683d714c0d4f6229e183111728950abc |
| D:/temp/gass-stage05-http-compare-7p7_v9mu/stage2-http-analysis.json | fbe5a46adfbacdadbedac46bbac10ff64fef21929d48335ec770aa3b641488fb |
| D:/temp/gass-stage05-historical-dbs-f52wiza8/result.json | bf775e949b67f6e1246c921fe872b33a569ded28ffdfa274594723d13760ab61 |
| D:/temp/gass-stage05-restart-1795758188339/result.json | 6ac5c71c08dd597d6b6d7e089fe69bf949e081e358b6e4804446b252c80e4688 |
| D:/temp/gass-stage05-prior-restarts-9z6pizp2/pending_restart/pending-restart-trace.json | 9e801fd5be030e97d88d2e3ea79f7ae7f6b1294ff96687f73e98dcd55ad01c32 |
| D:/temp/gass-stage05-prior-restarts-9z6pizp2/task_restart/task-restart-trace.json | 897ebddedcb3781f327ef179619a8b47df90faf5be7d8d1afeebf633b4778fe7 |
| D:/temp/gass-stage05-prior-restarts-9z6pizp2/rule_restart/rule-restart-trace.json | 211c1a74347676586f122df8ec58ef7ecf6d26ac0fe8ac96733a22db8c5dfe1a |
| D:/temp/gass-stage05-prior-restarts-9z6pizp2/concurrency/candidate-concurrency.json | b1aecb405c3e5f96b4b364744feec7555b0e0e2c5f8bac271bb8ac81360652a9 |
| D:/temp/gass-stage05-legacy-fixtures-lbfb15g6/candidate-browser-verified-meta.json | 22df83f5960c02e1c996af9e57c36f18f653fe4a20b68f2d29bc03fc11a7f33f |
| D:/temp/gass-stage05-legacy-fixtures-lbfb15g6/graph.log | 72d6ab275d60c1505d4ea2557eca1412c8ee6d25125ec0dc95439274932f1064 |
| D:/temp/gass-stage05-restart-1795758188339/legacy-smoke.log | fbe421420c3617d0e500d9e6d942d3ae7021f98ad0017b80c8711dc9e4ae5206 |

[冻结清单](check-manifest.json) · [本阶段基线](baseline.json)

本机日志 `gass-stage05-backend-full.log` 的 SHA-256 为 `846c8a98d1c22808d8a74a40df68281b532fc7aaeb38e8c697cbf7a7355903e7`。

本机日志 `gass-stage05-format.log` 的 SHA-256 为 `632b9bb941caa51cdd90f2921aecc138b7d5d976afbeedc6ebb3ff90c2cbad01`。

## 首次独立验收缺陷修复

本轮只修复 STAGE05-001、STAGE05-002 和 STAGE05-003。原基线、两份指南、冻结清单、批准记录和自动门禁条件不变。第一次独立验收的报告、结果、门禁和证据索引按原始字节保留。原候选是 28b903253a2f73da33b60a9a0e836eaf8daae92e。

### STAGE05-001 Java 包循环

根因是 SimulationTypes.Scenario 直接引用 knowledge.ExpansionPolicy。策略校验和知识合并又使用共享 World、State 和本体校验，形成由共享类型进入知识实现并回到共享类型的环。

新增 contract/ExpansionInput.java 和 contract/FrozenExpansion.java。场景只存无业务依赖的冻结 DTO，保留 JSON 字段名、空字段省略和原构造入口。ExpansionPolicy.java 在知识侧显式转换并校验，WorldService.java 和 KnowledgeExpansionService.java 通过该边界读取策略。没有 Maven 模块依赖调整。scripts/acceptance/test_stage5_architecture.py 在原实现观察到 knowledge → simulation → knowledge，修复后断言无该环并检查共享契约包没有模拟实现依赖。

### STAGE05-002 继承余额的模拟来源缺失

根因是历史 Fork 已保存精确快照和外部导入收据，但来源读取只扫描子运行自己的 WORLD_STATE_CHANGED，遗漏该快照吸收的祖先变更。

RunStateRepository.java 根据持久分支谱系逐级取每个父运行的原始事件截点。KnowledgeExpansionService.java 用导入收据及有 Action 身份的已提交字段差异返回原 sourceRunId 和 eventSequence。旧记录若没有可证实的字段差异或来源坐标，只保留可确认的字段来源，不造记录。没有迁移或回写历史。KnowledgeRuntimeTest.java 验证导入、模拟转账、前后及嵌套分支、重导入以及子分支单独修改。verify_knowledge_restart.py 在 C 为 4900 分后杀掉 JVM、关闭本地 MCP，验证前后分支、历史快照、原事件坐标与收据重试。

### STAGE05-003 局部结果完成外部全图目标

根因是完成工具只校验有效授权、图谱和覆盖修订及路径搜索完整性，没有将目标的结论范围与证据范围对齐。旧完成记录也可能直接满足判定。

SimulationTypes.java 和 WorldService.java 支持冻结 evaluationPolicy.objectiveScope。ObjectiveEvidence.java 统一校验目标范围、查询授权、图谱和覆盖修订、搜索完成、截断及分页。RunGraphReadService.java 标识授权运行子图。CompleteObjective.java 在证据不足时记录 OBJECTIVE_COMPLETION_DEFERRED，EventRunPolicy.java、RunTerminationPolicy.java 和 ObjectiveReviewService.java 稳定处理延后、DATA_REQUIRED 及范围不明确。当前系统的局部结果和 Provider 的范围内 COMPLETE 不构成外部全图证明，所以缺少可验证的全图范围、来源和版本时保持待补数据。ObjectiveCoverageTest.java 覆盖本地、外部、模糊范围、UNKNOWN、PARTIAL、COMPLETE、搜索与授权边界。原 ReviewerStage5TimingTest 同时复验模拟第 9 个 tick 的本地目标仍能在新版本重验并正常完成。

### 修复后的开发测试

- Maven 后端全量 155 项，累计原夹具 66 项（第一至第四阶段 47 项、第五阶段 19 项），均无失败、错误或跳过。原分支来源和外部全图复现断言均通过。Spotless、后端打包通过。
- pnpm test 86 项、生产构建、旧 HTTP/SSE/Fork 冒烟、原图谱与证据夹具和 Chrome 生产构建回放通过。生产构建仍有已有的 Comparison 分块体积提示。
- 实际 JVM 复跑第三阶段待处理与活跃任务恢复、第四阶段 ECA 事务切点恢复及第五阶段断源后的模拟字段来源。门禁单测 37 项通过，真实业务 MCP 与外部 LLM 按冻结范围未启用。
- 本轮是开发自测。新的 Stage Gate 结果与阶段准入由独立复验生成。

| 证据 | 本机路径 | SHA-256 |
|---|---|---|
| 原候选的原始架构脚本 | D:/temp/gass-stage05-fixes-red-df58edfn/review-input-audit.json | e8f55f4f9e127205b075b3662bd054e0be5372100a2f4f29bd71c418ed684083 |
| 原候选的两处断言复现 | D:/temp/gass-stage05-fixes-red-df58edfn/original-reproduction.log | bc617a522b4aa4ebfe7547f3d7e273481135a54a9ab4cc2a0e085f43580599ef |
| 修复后的包检查及冻结校验 | D:/temp/gass-stage05-fix-architecture.json | a134dfb28b664663c7f63ea9c5d952a8154954993da81efd30a509bfbb05665c |
| 后端全量及打包 | D:/temp/gass-stage05-fix-final-backend.log | fc40a9db66e259df5abc214acb832a88189024380b0f4b11cf8e595f7c4c3d46 |
| Spotless | D:/temp/gass-stage05-fix-format.log | f3057aa688f1c446d4a949b0dc0eaa1d412cc3a68eea3a777197866b99d87a93 |
| 前端全量及构建 | D:/temp/gass-stage05-fixes-frontend.log | 34877ac6870c814e00ccddf88b99f6d9aa51c25d48fc9eb63936d77411739dab |
| 门禁单测 | D:/temp/gass-stage05-fix-gate-tests.log | d9eff7286e9196a7da76d41040c520733945e9093bdbd33f8de7798b09ecbd76 |
| 原验收夹具和阶段一至四累计夹具 | D:/temp/gass-stage05-fixes-regression-zrxhocel/cumulative-final.log | 810644009554a59eff24cd913ef465e4f9249141d9d2d3819bf9cb9d8e97fe86 |
| 修复后原分支来源夹具 | D:/temp/gass-stage05-fixes-regression-zrxhocel/fork-source-difference.json | 8e253b1f74c307150c16c48b04dc21b6b6c49d0e7ffb74cd56e58caf316f0633 |
| 修复后原全图目标夹具 | D:/temp/gass-stage05-fixes-regression-zrxhocel/global-objective-scope.json | 60f2e37e7686962071bcb327ddb513353bc08e62b1ce76fff0550860af884940 |
| 阶段三待研判进程恢复 | D:/temp/gass-stage05-fix-prior-processes-ns68hvnn/pending_restart/pending-restart-trace.json | 842a69dbc56f8c2bae0b4197d80a65061e1cf08f83e7bf28ac500a92d3c64684 |
| 阶段三任务进程恢复 | D:/temp/gass-stage05-fix-prior-processes-ns68hvnn/task_restart/task-restart-trace.json | e8d3aec277bfb4be371fd742bd6b844bb20f5ea5dd801cbbd77c18a8305d749a |
| 阶段四 ECA 进程恢复 | D:/temp/gass-stage05-fix-prior-processes-ns68hvnn/rule_restart/rule-restart-trace.json | f930e07082af8fe02cf09e01371fe6a4f22d6ecdf93ee039d3e31bca1fbfe308 |
| 浏览器生产构建回归 | D:/temp/gass-stage05-fix-legacy-xphg795z/candidate-browser-verified-meta.json | 6a6343e6f95d12f97d3db8bd15d1da68de09a94164c06d0ef8793be18bd7e68b |
| 修复后的断源重启来源回归 | D:/temp/gass-stage05-fix-final-restart-1795762364003/result.json | ddeafee06f0a2d112c05bdbcaa31e4f287d44dffadd098d229c8ddeff69b0f29 |

## 第二次缺陷修复（STAGE05-003）

第二次独立验收在候选 `177f62657eb800760a9263ed23989f1fb30596af` 上确认 E2E-K、S5-15 未通过。先以未修改的 EV-314 ReviewerStage5ScopeMatrixTest 复现。原候选运行 4 项，1 项失败。显式外部范围和当前局部目标行为符合预期；对未指定图谱范围、要求在 T0 比较数据源全部记录的任务，系统接受了外部覆盖为 UNKNOWN 的本地路径排名。

### 第一次修复遗漏的边界

第一次修复把声明的外部范围正确地传给证据校验，但 `ObjectiveEvidence.goalScope` 对未声明范围的目标还使用模拟时刻或局部词语片段推断 LOCAL_WORLD。T0 由此隐式改写了结论范围。`complete_objective` 随后只按运行子图规则校验引用，导致当前授权子图的完整搜索被拿来支撑数据源全量结论。最终评估还存在从既有完成事件和模型摘要产生完成表述的路径。

### 服务端验证和输出

- `ObjectiveEvidence.java` 与 `ObjectiveProof.java` 分别处理目标范围和证明。优先采用冻结的结构化范围。扩展场景中的自由文本须具有可验证的局部边界，或经受限的单对象观测语法绑定到唯一的冻结对象并由授权点查证实；其余无明确范围的请求保留为 UNDETERMINED。T0 或其他逻辑时刻继续约束评价时间，独立于结论范围。
- `RunStateRepository.java` 提供运行、图谱版本、任务有效授权及覆盖修订。`CompleteObjective.java`、`EventRunPolicy.java`、`RunTerminationPolicy.java` 与 `ObjectiveReviewService.java` 使用同一套充分性判断。分别核对来源、范围、授权、版本、搜索完成、截断和分页。无法证明目标时记录 OBJECTIVE_COMPLETION_DEFERRED，已有完成事件也须在扩展场景重新验明证据。扩展场景的完成摘要和最终结果由服务端从验明的证据生成，并描述结果所适用的图谱范围。
- `SimulationTypes.java` 与 `WorldService.java` 支持可选的冻结 `evaluationPolicy.externalExistence`。`KnowledgeExpansionService.java` 与 `HierarchyRuntimeHost.java` 仅从已经授权且实际返回指定记录的外部点查生成来源、版本和记录标识证明。合法存在性目标即使在整体覆盖 UNKNOWN 时仍可完成。缺少目标匹配的可核验全量证明时，外部全量排名、否定结论或不确定范围的目标仍需补证；局部标记 COMPLETE 也无法满足外部全量需求。兼容旧的冻结策略、构造接口及事件数据。
- 原基线、批准、冻结清单和 Stage Gate 保持原样。两次独立验收的正式记录和原始证据分别核对 335 项、330 项 SHA-256。累计回归再次覆盖包边界、历史分支来源、权限隔离、事件去重、暂停和重启恢复及 ECA 传播。真实业务 MCP 保留原批准适用条件，本轮使用本地测试服务。

### 开发测试

- 在修改实现前增加失败回归。`ObjectiveCoverageTest.java` 覆盖显式外部 UNKNOWN/PARTIAL、不同措辞的无边界全量请求、带时刻的全量请求、否定性和模糊范围、完整覆盖与搜索截断和覆盖范围不匹配，以及过期与非授权证据。`ScopedCompletionTest.java` 覆盖拒绝后无完成事件、授权当前子图排名、单对象观测和服务端最终报告。`KnowledgeTaskGatewayTest.java` 使用本地外部服务验证准确的存在性证据、旧修订和窄授权。
- JDK 21 上用 Maven 3.9.16 离线执行 `mvn -B -o -s <本机设置> package`。后端 160 项通过，无失败、错误或跳过，打包和 Spotless 通过。原验收夹具使用隔离副本运行，合计 71 项通过，包含前四阶段累计 47 项及本阶段 24 项。同一份 EV-314 在修复后 4 项通过，原时刻夹具仍在允许时间完成合法局部目标。
- `pnpm test` 86 项通过，`pnpm build` 退出 0，仍有已有的 Comparison 分块体积提示。`python scripts/acceptance/test_stage5_architecture.py` 通过，源码和编译后包图均无循环。`python -m unittest discover -s scripts/acceptance -p test_stage_gate.py` 37 项通过。
- 实际 JVM 复测第三阶段待研判与执行中任务重启恢复、第四阶段 ECA 事务恢复；第五阶段以本地 MCP 完成导入、模拟更新后中断进程与关闭知识源，重启后通过历史分支、字段来源和旧 HTTP/SSE/Fork 冒烟。
- 本记录为开发自测。第五阶段待第三次独立验收。

| 证据 | 本机路径 | SHA-256 |
|---|---|---|
| 原 EV-314 在旧候选上的断言失败 | D:/temp/gass-s5-scope-red-opjclayr/reproduction.log | be4292b1a9117f7be6ad0e6ebdc2363cfea26fb73403120a34a2f4e5f4d1ee5b |
| 原候选的带时刻全量误判 | D:/temp/gass-s5-scope-red-opjclayr/scope-timed-provider.json | 1e6500e2098bbb9c85a22cbcffa01672bbbac5b31bdf6d86a7a210492007f7ce |
| 后端全量、格式校验和打包 | D:/temp/gass-s5-scope-full.log | 2c46b4bf76795813cc9dcaf31cb3a89f1a265189348c1ef88ab853cf75f7380a |
| 原验收夹具与累计回归 | D:/temp/gass-s5-scope-green-ho8oka72/cumulative-final.log | bff49004520331d8aedec4dc7b4ee5da59846d2b5a031684e6e548d8d878be96 |
| 同一带时刻目标修复后延后完成 | D:/temp/gass-s5-scope-green-ho8oka72/scope-timed-provider.json | cd3eccf2975f03ea55bc2d6214a1ebf55adeaba602de7a61dc8393ea5a890c6d |
| 同一显式外部目标修复后待补数据 | D:/temp/gass-s5-scope-green-ho8oka72/scope-external.json | 0049ad9e939892eebc0284130c0d900bf12e8999575dcce07a038210b9c2729c |
| 同一当前局部目标修复后正常完成 | D:/temp/gass-s5-scope-green-ho8oka72/scope-local.json | 13dcd78f205c377ad2cc582c0f1b4e16663b6985a4ce5021eef3dc09b33ccd49 |
| 前端全量及生产构建 | D:/temp/gass-s5-scope-frontend.log | 93d223f6adb533dce22b7fe4c9ca001df8c562ac608d4f5b10265352cfacc6bb |
| 源码和编译包图、清单与原始证据核对 | D:/temp/gass-s5-scope-immutable-architecture.json | cdf8018c66b2590dbc979848ab016fea2a3653095d335abc37345d38ff1f68ff |
| 第三阶段待研判进程恢复 | D:/temp/gass-s5-scope-prior-processes-e2dgjdh8/pending_restart/pending-restart-trace.json | 2b7bee0c75bfa9cfe2e2a24741512662aa73f6c49d242de484cd1f9b70bf5fe3 |
| 第三阶段任务进程恢复 | D:/temp/gass-s5-scope-prior-processes-e2dgjdh8/task_restart/task-restart-trace.json | 37649c3bd7f695063586309cae1475a001a7263c65258c8e5515003f794e4aa4 |
| 第四阶段 ECA 进程恢复 | D:/temp/gass-s5-scope-prior-processes-e2dgjdh8/rule_restart/rule-restart-trace.json | cfc120023a2e51ffe41fa90f94f2d3795b2b269115ea0c9404b1e67b7cb8fb29 |
| 最终产物的第五阶段断源重启及分支来源 | D:/temp/gass-s5-scope-final-restart-1795765685494/result.json | e5d87e1b43f32413daf66f3b3833a88218d567e9a8609061c5fddd4217ba1649 |
| 最终产物的旧 HTTP/SSE/Fork 冒烟 | D:/temp/gass-s5-scope-final-restart-1795765685494/legacy-smoke.log | 770795a0a58bbb4ce6edc3b1ad9aad189d46562dbfffbf9b355537f58a236908 |

## 目标契约专项调整（STAGE05-003）

第三次独立验收在 `c5293b03c59a5f4909a87d24d52ce1fcdb3ec259` 上确认 E2E-K、S5-15 未通过。旧实现仍在证据校验时用固定句式和配置推断目的范围，三种等价局部目标因此被延后。带 `RUN_GRAPH` 声明的外部全量比较绕过外部识别，虽只引用 UNKNOWN 覆盖下的局部图谱，仍写入完成并提前终止。

[专项设计](../../review/stage-05/objective-contract-design.md) 在 2026-11-27T16:55:32.1404119+08:00 收到负责人批准并记录，设计 SHA-256 为 `5a7936fb29d96560cb865704a85ed88da96004f13b379f4b8f8e60f0e27651db`。[专项批准记录](../../review/stage-05/objective-contract-approval.json) · [第三轮独立验收](attempt-03/review.md)

### 调整与兼容

- `ObjectiveContract.java`、`ObjectiveLanguage.java`、`ObjectiveContractResolver.java` 分离原文绑定、范围、完整性、证明要求和时间。有限中英文组合语法根据操作及限定域决定证明类型，歧义保留未确定，配置与原文矛盾显式保存为冲突。`ObjectiveDraftService.java` 通过已有入口提供解析预览，创建运行不新增模型调用。
- `SimulationTypes.java`、`WorldService.java`、`RunService.java` 在原 JSON 结构保存或冻结服务端生成契约，客户端回传契约由服务端重算。`RunStateRepository.java` 为旧运行从冻结快照构造只读的兼容视图。新运行与分支使用冻结原文摘要和对象绑定；既有事件、快照和回放不回写。
- `ObjectiveProof.java` 与 `ObjectiveEvidence.java` 核对证据类型、绑定、授权、运行版本、覆盖修订、算法完整性和观测时点。`CompleteObjective.java`、`EventRunPolicy.java`、`RunTerminationPolicy.java` 和 `ObjectiveReviewService.java` 共用此判定。新目标完成事件关联契约摘要，重验拒绝未来引用。严格时钟在同刻待办及既有终止条件下安排精确观测时点，最早评价时点只约束评价。
- 外部存在性继续通过来源版本明确且获授权的精确点查证明；源范围未知、部分或不可核实完整时，外部全量要求仍待补证。固定 HTTP 模型夹具沿用原协议，无新增人工步骤。真实外部 LLM 及业务 MCP 按原批准适用条件执行，本轮使用本地测试服务。

### 开发测试

- 修改实现前，`ScopedCompletionTest` 共 11 项，8 个新增断言按预期失败。新增覆盖等价表达、冲突、错误绑定和时点、历史未来引用；`KnowledgeTaskGatewayTest` 同时验证场景编辑不改运行契约、Fork 及精确时点。
- JDK 21.0.8、Maven 3.9.16 离线执行 `mvn -B -o -s <本机设置> package`。后端测试 170 项，通过 Spotless 和后端打包。`pnpm.cmd test` 86 项，`pnpm.cmd build --outDir <隔离目录>` 退出 0，保留已有的 Comparison 分块体积提示。
- 隔离执行原验收夹具 `Reviewer*Test` 共 86 项，均无失败、错误或跳过。前两轮范围夹具 1/1 和 4/4，第三轮 14/14，外部点查 1/1。第三轮三种局部目标各记录一次完成，配置冲突记录 `GOAL_SCOPE_CONFLICT`，保留 `OBJECTIVE_NOT_VERIFIABLE` 终态。另有前四阶段权限、资金、调度、恢复及 ECA 回归。
- 实际 JVM 复跑阶段三待研判及活跃任务、阶段四 ECA 事务恢复、阶段五断源后的模拟属性来源及历史分支，旧 HTTP/SSE/Fork 冒烟通过。架构回归通过，源码与编译包依赖均无环，门禁单测 37 项通过。
- 已核对原清单摘要、批准及三轮原始索引（335、330、375 项），另核对评审归档 24 项。门禁执行逻辑和验收标准沿用已冻结版本。第五阶段待第四次独立验收。

| 证据 | 本机路径 | SHA-256 |
|---|---|---|
| 旧候选新增断言复现 | D:/temp/gass-s5-contract-red.log | 423acc642b7162eb25e7c6ca3256612368e6e78334cc75b98ff1ceea633b176d |
| 最终后端全量和打包 | D:/temp/gass-s5-contract-full-final.log | 453065bae9f2aae9af246073d7250bf75160aff0287afa6466ae4de686ea4713 |
| 原样验收夹具及累计回归 | D:/temp/gass-s5-contract-cumulative-t5a_s44r/maven-final.log | 6b6c771b50c4d93caead13774054ec700d9580480f11f849e9b1331b33771e42 |
| 结构化声明冲突判定 | D:/temp/gass-s5-contract-cumulative-t5a_s44r/natural-structured-local-conflicts-with-goal.json | c5856d64c67a6c2ad4c5030426396eb1e92ebbbdbcc986b561394ccdc279d741 |
| 英文同义局部目标 | D:/temp/gass-s5-contract-cumulative-t5a_s44r/natural-paraphrased-bounded-ranking.json | 12100643eef71c4109c454e0e0109fedefd457324fd22f24e1f560f72197c6e9 |
| 中文局部目标 | D:/temp/gass-s5-contract-cumulative-t5a_s44r/natural-chinese-bounded-ranking.json | 3b74dbbf44e9b846cb959f6d03cc2d9a96d9fdf4419504eddae130ef5b80c2f5 |
| 带时点的局部目标 | D:/temp/gass-s5-contract-cumulative-t5a_s44r/natural-timed-bounded-ranking.json | 28efeecd74ed198d3c82b933914c380cb833d6833ae5325ec175ac35637ef780 |
| 外部点查证明 | D:/temp/gass-s5-contract-cumulative-t5a_s44r/external-witness.json | b19fd746033286458b53a201c74c8ce701619fe9a4e921bbf7dabfd3ee54a027 |
| 前端全量及生产构建 | D:/temp/gass-s5-contract-frontend.log | e7261cb30504fe3a19c7c2dbf0d1a116a4d77033c372ef890b5fde7e2a5577cc |
| 架构及门禁单测 | D:/temp/gass-s5-contract-gate-tests.log | 64daf8f7e2e052d6b1a26296d9d3ea8378409caee2da00e0b41a6859d924a95a |
| 冻结、归档及源码和字节码架构 | D:/temp/gass-s5-contract-integrity.json | 2a3ec9a3c9bfa102107554ce4db526f774bd08a3a75f042e2b0dcc04f97cd36e |
| 阶段三待研判真实进程恢复 | D:/temp/gass-s5-contract-process-z5gf1hay/pending_restart/pending-restart-trace.json | 3ec3d1c6ee7cc1cd683b43f28ab4c4d25f59f5b93e38a41b978f04ac5d40ca75 |
| 阶段三活跃任务真实进程恢复 | D:/temp/gass-s5-contract-process-z5gf1hay/task_restart/task-restart-trace.json | 542d22d246901b9b75d00065737fb51b000c2135edacf473990b004e9f057017 |
| 阶段四 ECA 真实进程恢复 | D:/temp/gass-s5-contract-process-z5gf1hay/rule_restart/rule-restart-trace.json | 287682bda80c4bc2084ae81a6f48fa333aaddc7257d956c7204265e1d2ff719a |
| 阶段五断源后重启和历史来源 | D:/temp/gass-s5-contract-process-z5gf1hay/knowledge-evidence/result.json | e0dcb418bf1cdf31fabc2b045c6363d7a94f44d9bc1b0ca312ed114b4ef776cc |
| 原 HTTP/SSE/Fork 冒烟 | D:/temp/gass-s5-contract-process-z5gf1hay/knowledge-evidence/legacy-smoke.log | 2f596e916c893f77a1b44c1411739418d905f3131864bde50c6cd53785081ebc |

## 路径排名证据绑定专项调整（STAGE05-003）

第四轮在候选 `dc602d74da2957155fcf489c734d3c31d04a8fa4` 上确认 `E2E-K`、`S5-15` 未通过。原始 `EV-362` 夹具隔离复现为 6 项中 1 项失败。全终点目标的冻结终点为空，旧证明把空值当作通配符，接受了单终点完整搜索。重现中单终点最高计数为 1，全终点为 2。

负责人于 2026-11-28T18:31:29.9847467+08:00 批准本轮方案。方案 SHA-256 为 `2ecc1887ef5856a14228a6b1647f55de4a7fffd719acb51017cb8eaad0a9a7c5`。[专项方案](../../review/stage-05/path-ranking-proof-design.md) · [批准记录](../../review/stage-05/path-ranking-proof-approval.json) · [第四轮失败记录](attempt-04/review.md)

- `ObjectiveContract`、`ObjectiveContractResolver` 和 `ObjectiveLanguage` 冻结终点模式、起点选择规则、不同对象计数指标、本体类型与明确提出的最大跳数。缺少固定起点且契约未允许选择时，查询无法完成目标。
- `RunGraphReadService` 和 `WorkerTools` 保留工具原输入，记录与执行和缓存一致的 `effectiveArguments`。`GraphQueries` 分开记录深度剪枝、预算耗尽和并列项截断。允许指定边界内的完整搜索，未指定深度的目标要求实际搜索穷尽。
- `ObjectiveProof` 与 `ObjectiveEvidence` 对照目标及有效执行语义，`CompleteObjective` 在延后事件记录补查提示。全终点拒绝有 `to` 的查询，固定终点要求精确匹配，现有全终点结果只返回全域最优和并列项。新完成、旧记录重验、终止和最终研判通过同一检查。旧审计从服务端排名结果及原参数恢复证明，旧事件、原契约和回放保留。
- 横向检验了对象观察对实际 `entityId` 和返回记录的双重匹配，外部点查继续绑定来源、记录、版本、权限和原执行范围。真实业务 MCP 与外部模型沿用批准范围，验证使用本地服务。

### 开发验证

- 先编写回归，旧实现执行 `ScopedCompletionTest` 共 15 项、2 项按预期失败。修复后验证固定与全终点、错起点、错类型、无关查询、缺失绑定、深度、并列截断、补查、历史重验、最终报告及缓存参数。对应 `ScopedCompletionTest.java`、`ObjectiveGraphQueryTest.java`。
- 后端 Maven 离线 `package` 与 Spotless 通过，175 项无失败、错误或跳过。前端 `pnpm.cmd test` 86 项，`pnpm.cmd build --outDir <隔离目录>` 成功，保留已有 Comparison 分块大小提示。
- 前四轮原始夹具及累计回归 92 项全部通过。第四轮原样 6 项全部通过。单终点完成申请写入延后事件并提示省略 `to`，全终点对照以 `OBJECTIVE_REVIEW_COMPLETED` 终止。第三轮原样 14 项、外部点查及前两轮范围与分支来源夹具均通过。
- 37 项 Stage Gate 单测、源码及字节码依赖无环检查通过。实际 JVM 验证待研判、活跃任务恢复、ECA 事务及第五阶段断源后的历史来源，旧 HTTP/SSE/Fork 冒烟通过。四轮原始证据 335、330、375、391 项摘要再次核对。第五阶段待第五次独立验收。

| 证据 | 本机路径 | SHA-256 |
|---|---|---|
| 旧实现的新增失败断言 | D:/temp/gass-s5-path-proof-red.log | 2792e6ebcbc81bebcf6ce8111d93e7056283ce65c083e92d77357bd5e1917d53 |
| 最终后端全量、打包和 Spotless | D:/temp/gass-s5-path-proof-full-final.log | 221ce089da95f2ac90f07af4157d21bf6b4f14dcd4d2fb8722121e510c49ec26 |
| 前端全量及生产构建 | D:/temp/gass-s5-path-proof-frontend.log | 068eb0386488b1a8a0267d13b2f09ed3cd81ccca7190fd32c3723b37fe1cfd87 |
| 原样夹具和累计回归 | D:/temp/gass-s5-path-proof-cumulative-349l9xcl/maven-final.log | f129ee29aed1f510f982ba2dd249b56ff5121393637583d51e1711f1a7b20c48 |
| 拒绝单终点替代全终点 | D:/temp/gass-s5-path-proof-cumulative-349l9xcl/ranking-all-paths-one-target.json | d4f77004ca32954dde5036c4c731743346610b6a2ced2a958cb026ff5db0ee03 |
| 全终点证据正常完成 | D:/temp/gass-s5-path-proof-cumulative-349l9xcl/ranking-all-paths-no-target.json | c3102cebdb4734b542d7f365b1695419c6ba2239b591d8f3962bef8aabb4da4e |
| 匹配固定终点 | D:/temp/gass-s5-path-proof-cumulative-349l9xcl/ranking-targeted-match.json | 0e74593636636e94140ca9a36bd6827d96118726c20dcdf18d057e469e5ef356 |
| 拒绝错误固定终点 | D:/temp/gass-s5-path-proof-cumulative-349l9xcl/ranking-targeted-mismatch.json | 225b153252a126c7a9c01e193fcb776c2535c20d58d7b2326676d180308c3637 |
| 门禁单测和架构断言 | D:/temp/gass-s5-path-proof-gate-tests.log | 62d74f7d1b35e40f30c5889a9f04f4da0cac35d4ecff1e229a43ba0c571eabcd |
| 冻结和原证据完整性、源码及字节码检查 | D:/temp/gass-s5-path-proof-integrity.json | 03c012e592e5bf099a7f8a28a0e2475225e17ce894f9012c319eb9a4230c71e7 |
| 待研判进程恢复 | D:/temp/gass-s5-path-proof-process-1tv13bg9/pending_restart/pending-restart-trace.json | df7e7af0ec2c242fd9087d0a4697a8228722eb9df61a15550e422ae6b7f0883c |
| 活跃任务进程恢复 | D:/temp/gass-s5-path-proof-process-1tv13bg9/task_restart/task-restart-trace.json | c8f034347f5ace4f7b9ad97337a0661c589b7cbf95fd42fed1d19e29228ab8f2 |
| ECA 进程恢复 | D:/temp/gass-s5-path-proof-process-1tv13bg9/rule_restart/rule-restart-trace.json | 90428518f0e3b1e92e78d81f428489a0610eb1b7af12a3af7318ea4b15e5c53a |
| 第五阶段断源重启及历史分支 | D:/temp/gass-s5-path-proof-process-1tv13bg9/knowledge_restart/evidence/result.json | 7262dec5492548042673f0fdee2a0c29b5f1809be6545bf84ba1ef732e5a2828 |
| 旧 HTTP/SSE/Fork 冒烟 | D:/temp/gass-s5-path-proof-process-1tv13bg9/knowledge_restart/evidence/legacy-smoke.log | 7ac057e228357e0a4c0078dbb737a8d092c3be08d57c01eca03e0540099c3853 |
