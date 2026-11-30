# 第五阶段最终架构评审

前次源码评审为 `871e07735ccf7dece1ba2c4be0370f17d600df92`，通过候选为 `bc16eafe3e8a058310689cff88786e1fb55ab979`。两者之间变更 20 个后端文件，重点是冻结目标、统一证明、查询审计和回归。合并后的 `main` 以通过候选为祖先，候选之后提交的是验收登记、总结及纯归档材料。合并时逐路径核对业务、测试、迁移、配置和脚本的 Git 对象，主分支精确提交可由 `git rev-parse main` 核验。[前次源码评审](STAGE05-003.md) · [第五次独立验收](../../acceptance/stage-05/attempt-05/review.md)

| 职责 | 核心文件 | 最终决策 |
| --- | --- | --- |
| 冻结目标 | 新增 `contract/ObjectiveContract.java`、`objective/ObjectiveContractResolver.java`、`objective/ObjectiveLanguage.java`，修改 `SimulationTypes.java`、`WorldService.java`、`ObjectiveDraftService.java` | 原文和结构化声明形成带版本、冲突状态、语义范围、完整性、证据绑定与观测时点的契约。草案可预览解析结果，运行创建冻结契约。 |
| 恢复和审计截点 | `runtime/RunService.java`、`runtime/RunStateRepository.java`、`history/HistoryService.java` | 旧快照保持可读，继续旧运行时用冻结场景和初始图谱推导兼容视图。历史 Fork 继承分支点前有效的来源、身份、授权和收据。 |
| 证明和完成 | `evidence/ObjectiveProof.java`、`evidence/ObjectiveEvidence.java`、`agent/CompleteObjective.java`、`agent/ObjectiveReviewService.java`、`runtime/EventRunPolicy.java`、`runtime/RunTerminationPolicy.java` | 同一校验用于完成、终止、旧事件重验和最终报告。复查同运行审计、时间、权限、图谱版本及覆盖修订，服务端生成受证据限定的结论。 |
| 搜索和审计 | `graph/RunGraphReadService.java`、`graph/GraphQueries.java`、`agent/WorkerTools.java` | 查询与缓存使用同一有效参数。保留原输入，新增 `effectiveArguments`。区别终点域、显式深度、剪枝、访问预算耗尽和并列截断。 |
| 外部读取和提交 | `knowledge/KnowledgeGraphProvider.java`、`knowledge/McpKnowledgeGraphProvider.java`、`knowledge/OntologyMapping.java`、`knowledge/SubgraphImport.java`、`runtime/KnowledgeExpansionService.java`、`runtime/HierarchyRuntimeHost.java` | Provider 为服务端配置的只读端。导入凭候选审批并进入统一状态提交。动态授权受任务有效范围约束，来源和撤销可回放。 |

```mermaid
flowchart TD
    W[场景原文和结构化声明] --> C[校验并冻结目标契约]
    W --> P[冻结外部源策略]
    P --> KG[只读查询与候选]
    KG --> I[授权审批与原子导入]
    I --> S[图谱快照、来源与覆盖修订]
    S --> Q[授权查询及有效参数审计]
    KG --> E[有版本和授权的外部点查]
    Q --> V[ObjectiveProof]
    E --> V
    C --> V
    V --> F[完成或延后事件]
    V --> T[历史重验、终止和最终报告]
```

## 迁移、API 和前端

- 阶段相对原基线只追加 `V14__knowledge_import.sql`、`V15__knowledge_scope.sql`。V14 保存候选和导入收据，V15 加入任务绑定、覆盖修订、审批及撤销。V1–V13 逐字节保留。前次评审与最终候选之间没有新迁移。契约及有效参数使用既有场景、运行和事件 JSON。
- 新增运行下 `/knowledge` 的候选查询、检查、审批导入、拒绝、授权撤销和来源查询。完成工具继续提交 `summary` 与 `evidenceSequences`。旧银行、信息流程的独立同输入对照辨认出 16 个新增有效参数审计，原查询结果、业务字段、状态码和事件顺序一致。
- 阶段五没有前端源码差异。既有界面继续展示结果、图谱、事件、回放及规则管理。新知识候选和来源能力经后端 API 与受控 Agent 工具提供。

## 验收及兼容边界

仓库测试扩展 `ScopedCompletionTest`、`KnowledgeTaskGatewayTest` 和 `ObjectiveGraphQueryTest`。第五轮执行原样 6 项排名域、原样 14 项自然语言及新增 19 项执行证明对照，覆盖固定与全终点、错起点和类型、搜索及截断、对象观察和外部点查。局部搜索和外部来源覆盖分开检查，授权点查只对精确版本的同一记录建立存在性证明。[独立证据索引](../../acceptance/stage-05/attempt-05/evidence-index.json) · [持久归档](closeout/README.md)

继续保护 `bootstart → app → common`、共享契约纯数据边界、Provider 网络 I/O 与写事务分离、导入与业务变化分离、分支时点及证据当前性。剩余维护边界为有限语义解析、外部全域覆盖证明、缺少旧审计字段时的回退和有界路径搜索。真实业务 MCP 按原批准条件不适用。
