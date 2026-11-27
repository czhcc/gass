# STAGE05-003 目标契约专项设计

待项目负责人批准。评审资料为 871e07735ccf7dece1ba2c4be0370f17d600df92，待修复候选为 c5293b03c59a5f4909a87d24d52ce1fcdb3ec259。本方案限定在第五阶段 E2E-K、S5-15。

## 复现与输入核对

核对了 AGENTS、两份指南、运行架构、评审说明、原冻结输入和三次独立验收报告。原冻结提交为 6f18fe2123ba006bba7da2c75cc9f298ca3ef5bf，基线为 2aa1f0b2344393304ca966b64f42669658ea12dd，清单 SHA-256 为 4a9da357bc353a32c41635f86b7dad51f767106b2380d39905728bcb4e71fbad。原批准时间为 2026-11-27T11:37:10.3187195+08:00，冻结时间为 2026-11-27T11:37:46.218553+08:00。四份冻结文件与原提交一致，核对了三轮索引的 335、330、375 项原始证据及 24 份评审归档的 SHA-256。

Windows 11、JDK 21.0.8、Maven 3.9.16。用 [归档复现脚本](reproduce.py) 分别执行四个 `--case`，通过 `MAVEN_ARGS` 使用本机 Maven 设置并离线运行。脚本按各自候选 SHA 导出后端，在隔离目录加入归档夹具。三份 HTTP 夹具使用归档脚本生成的临时管理员口令，点查夹具逐字节复用。输出根目录为 `D:/temp/gass-s05-contract-design-871e077`。

| 用例 | 实测总数 / 失败 / 错误 / 跳过 | 退出码 | 输出子目录及 Maven 日志 SHA-256 |
| --- | --- | --- | --- |
| attempt-01，首轮候选 | 1 / 1 / 0 / 0 | 1 | attempt-01-el454lp1，41e762b205e03f62948d8f6a7306308fff329293deb43cc05c6b42306357601e |
| attempt-02，第二轮候选 | 4 / 1 / 0 / 0 | 1 | attempt-02-3wies3tj，1588144fda5f7933112b254f5450f27ae902dbe0cc5c8519a5ad687df1a71bd7 |
| attempt-03，最新待修复候选 | 14 / 4 / 0 / 0 | 1 | attempt-03-hlt25x1y，071f2f8e72b7998608bf0f0c6b480c89a775fab46619d1e053be54145b0100ee |
| point-witness，最新待修复候选 | 1 / 0 / 0 / 0 | 0 | point-witness-gzbzmg5j，9f67ed57a75d2ef536604579b9bc4268e16acc2b7d1ed8117fbb75b7160e4c4b |

第三轮四个样本均引用第 10 号查询事件，路径搜索完备，外部覆盖为 UNKNOWN。英文改写、中文表述及带时点的英文局部目标均在第 14 号事件延后，终止原因是 `OBJECTIVE_NOT_VERIFIABLE`。配置 `RUN_GRAPH` 且原文要求比较源中全部记录的样本在第 14 号事件错误记录完成，最终为 `ANSWERED`，以 `OBJECTIVE_REVIEW_COMPLETED` 终止。外部点查夹具证明指定来源版本的记录存在，并拒绝缺失记录、不同查询、错误接收角色和过期修订。[第三轮报告](../../acceptance/stage-05/attempt-03/review.md) · [独立验收原始轨迹](evidence/attempt-03/EV-351-natural-language-outcomes.json)

## 候选调用链

```mermaid
flowchart TD
    Draft["POST /scenario-objectives/draft → ObjectiveDraftService.generate"] --> Conditions["可编辑 CEL 条件草案"]
    Conditions -.-> Save["POST/PUT /scenarios → WorldService.scenario"]
    Input["原文 + EvaluationPolicy"] --> Save
    Save --> Scene["scenario.definition_json → RunService.create"]
    Scene --> Frozen["simulation_run.scenario_json + world_json + 初始快照"]
    Frozen --> Context["RunStateRepository / HierarchyRuntimeHost → 冻结配置和有效授权"]
    Query["WorkerTools.query → RunGraphReadService → GRAPH_QUERY_RESULT"] --> History["持久审计事件"]
    External["HierarchyRuntimeHost → KnowledgeExpansionService.queryForTask → EXTERNAL_GRAPH_QUERY"] --> History
    Context --> Scope["ObjectiveEvidence.goalScope + ObjectiveProof 的句式判断"]
    Scope --> Proof["ObjectiveProof.assess / recorded"]
    History --> Proof
    Proof --> Complete["CompleteObjective → 完成或延后事件"]
    Complete --> History
    Proof --> Term["EventRunPolicy.answered / verdict、RunTerminationPolicy.completionInRound"]
    Term --> Evaluate["concludeEventRun / evaluateHorizon → SCENARIO_EVALUATED、终止原因"]
    Proof --> Report["ObjectiveReviewService.review / scopedReview → 最终报告"]
    Evaluate --> Report
```

`WorldService.scenario` 校验选项、评价边界及来源存在性，允许矛盾的原文和 `objectiveScope` 同时持久化。`RunService.create` 将场景 JSON 原样冻结。`ObjectiveEvidence.goalScope` 运行时先检查外部短语，再使用声明范围或有限的局部句式。`ObjectiveProof` 又用单对象观察和固定排名句式补充证明约束。配置冲突和同义表达在此产生错误范围，统一证明检查随后把结果传给完成、终止及最终研判。

## 建议批准的调整

### 目标契约与冻结

在 `EvaluationPolicy` 增加可选的服务端生成 `objectiveContract`，类型放在纯数据的 `simulation.contract`。现有 `objective` 保存原文。契约包含已持久化原文的 SHA-256、格式版本及解析规则版本，完成事件引用契约摘要。

| 字段 | 含义 |
| --- | --- |
| 解析状态及原因 | `RESOLVED`、`UNDETERMINED`、`CONFLICT`。记录原文里的范围约束、歧义和声明冲突 |
| 目标范围 | 当前授权运行图谱、外部限定域、外部全量域或未确定。外部域绑定已配置来源及查询选择器，来源或域无法唯一识别时保留未确定 |
| 完整性 | 正向存在、完成指定查询或穷尽绑定的数据域。全量排名、全局最优和否定结论依据实际比较域要求完整覆盖 |
| 证明类型及绑定 | 图内点查、图内路径排名、授权外部精确点查、具备可核验完整覆盖的外部查询。按类型绑定对象、来源、起点、终点、排名类型或选择器 |
| 时间和完成条件 | 分别记录观测时点及最早完成边界。继续使用已有最早轮次、静默及地平线规则。完成须同时满足证明和既有评价条件 |

`WorldService` 保存场景时调用纯计算组件解析原文，校验声明及初始世界。已有 `objectiveScope` 和 `externalExistence` 继续作为结构化声明，来源、对象类型和唯一 ID 由服务端校验。客户端传入的解析状态、摘要或覆盖断言无证明效力，服务端重算契约。修改原文或绑定生成新契约。`RunService.create` 在现有事务中随场景 JSON 冻结经校验的版本，对未升级的旧场景用原文和所选初始世界生成首次冻结。创建运行无模型调用，复用现有 JSON 存储。

明确的域冲突保存为 `CONFLICT`，无法充分解析保存为 `UNDETERMINED`。两者仍可通过现有 API 创建运行和提交局部查询，完成请求会收到具体原因并记录延后事件，终态展示限制。可编辑场景及结果应能展示冲突。修改原文或绑定后，新建运行使用新契约。已有 HTTP 接口保留正常状态码和请求形状，无强制人工步骤。

### 有限语义解析与模型夹具兼容

用有限的中英文组合语法表达操作、操作对象、范围限定、量词、否定、时间和连接关系。词表对应图谱、来源、路径、实体类型和具体对象。动词、名词化表达和时间前缀均可产生相同语义结构。范围限定绑定它所修饰的操作，跨子句的范围扩张更新同一个比较域。比如路径排名能与当前授权图域或来源域组合，“包括源中的其余记录”把比较域扩到外部。时间修饰只修改时间约束。对已完整解析且未声明其他域的简短操作，可用旧结构化字段补齐域。未覆盖的范围相关分句、歧义对象或矛盾声明归为未确定或冲突。限制输入长度、结构深度，按组合语义推导，不按整句、夹具名称或单个词触发范围。

`ObjectiveDraftService` 及现有草案入口可随 CEL 草案返回候选语义和待补绑定。配置模型时可提出带原文坐标的候选，由服务端核对结构、原文坐标、对象和范围组合，无法核实的结果仅作编辑提示。创建、步进、完成及最终研判无额外语义模型调用。归档 HTTP 夹具按固定次序返回委派、查询、完成及报告工具，原 14 项继续使用同一请求及断言。`complete_objective` 继续接收 `summary` 和 `evidenceSequences`。冲突用例仍可运行到真正提交完成请求，拒绝来自已冻结契约。保留点查夹具使用的 `EvaluationPolicy` 和 `ObjectiveProof.Context` 构造入口。实施遇到无法兼容的交互要求时，提交具体冲突供负责人裁定。

### 证据、完成与旧数据

- `ObjectiveProof` 使用结构化契约和证明上下文。`ObjectiveEvidence` 保留审计可见性、投影和通用检查，任务有效授权沿用 `VisibilityPolicy`。服务端从 `GRAPH_QUERY_RESULT` 校验实际执行的查询范围、排序参数、分页及搜索状态。原文只限定图内的路径排名可取契约允许的完整排名，摘要描述实际起点、排名类型和授权子图；指定起点、对象或要求列举全部时须匹配相应约束。
- 外部存在性使用 `KnowledgeExpansionService` 产生的精确点查证明，匹配来源、已授权任务及接收角色、外部 ID、来源版本、运行版本和覆盖修订。外部限域及全量结论另外要求服务端核对数据集标识、选择器、来源版本、授权和实际执行覆盖，再检查搜索及截断。UNKNOWN、PARTIAL 及无可核验范围的 COMPLETE 返回待补数据。现有局部排名及不含可核验范围的外部覆盖标签都无法证明全源覆盖。本专项沿用已批准的接入能力。已查全的空结果、无授权和未验证覆盖分别呈现。
- `CompleteObjective` 只在证明通过后写入完成，事件保留兼容 `goalScope`、证明引用、图谱和覆盖版本，并追加契约摘要。`ObjectiveProof.recorded` 用完成事件之前的同运行审计重验，并核对冻结契约、当前有效授权、图谱版本及覆盖修订。`EventRunPolicy`、`RunTerminationPolicy` 与 `ObjectiveReviewService` 使用同一判定和原因。允许报告提供带范围的局部分析，外部全量目标仍待实际证明。调度和 ECA 待办继续按既有条件结算。
- 旧场景、运行、事件和快照仍可读取，历史回放保留原记录。旧运行继续推演时，以固定版本规则从冻结原文、初始图及配置构造只读兼容契约，并在运行上下文复用。扩展运行引用旧完成记录时以原引用重验，缺证明或契约有冲突则不能据此提前结束。旧条件评价和无扩展运行保留已验证的既有行为。Fork 使用父运行的冻结契约及分支截点，旧快照沿用同一兼容规则。恢复及回放使用持久数据，不重复调用模型、Provider 或执行 Action。
- 保持 `bootstart → app → common`。契约包无世界、运行、Provider 或证明实现依赖。`WorldService` 依赖纯解析校验，不反向依赖已有世界读权限的 `ObjectiveDraftService`。查询缓存继续按运行、图谱版本、授权及覆盖修订隔离，契约检查发生在引用证据时。

## 批准后的验证

1. 先以四个复现失败增加契约冻结与完成判定回归。用同义表达、范围替换、量词及否定、时间前后位置、跨分句范围扩张、对象绑定和未完整解析的输入验证组合规则。用同一局部目标改变时点，验证时间约束与目标范围分别生效。
2. 在同一新候选执行三轮归档夹具及点查，目标为 1 项、4 项、14 项及 1 项全部通过，夹具和断言沿用原件。专项补充精确绑定及不匹配、UNKNOWN/PARTIAL/COMPLETE、截断、已查全空结果和拒绝、旧证据版本、撤销授权、跨运行证明、历史完成重验、重启及 Fork。
3. 执行后端全量测试和格式检查、前端全量测试和生产构建、源码及字节码包无环检查、前四阶段累计回归和阶段五相关专项。复核第三轮原 98 项正确行为，重点复查历史分支来源、任务授权、严格时钟待研判、重启恢复及 ECA 去重。沿用原冻结清单、批准及 Stage Gate 标准。外部 LLM 和业务 MCP 适用条件沿用原批准，测试使用本地服务及确定性数据。
4. 开发自测后提交并登记新的候选 SHA、开发报告和进度，交由第四次独立验收。

请项目负责人批准两个设计决策。保留旧 API 的创建行为，在冻结契约中显式保存冲突并延后完成。无模型自动解析限于可验证的语义，超出范围时保留未确定并允许有明确范围的局部分析。
