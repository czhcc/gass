# GASS 前七阶段建设成果与总体架构评审报告

| 项目 | 内容 |
|---|---|
| 评审日期 | 2026-12-14 |
| 项目 | Graph Agent Simulation Studio（GASS） |
| 评审版本 | Stage 7 正式结项版 |
| 产品评审基线 | `c6313f39d425fce95fd3e80adfb095e80981a16b` |
| 正式通过候选 | `d6422a98651239c6b03b037f2f394266e0088803` |
| 评审方式 | GitHub 实际源码、工程树、数据库迁移、关键前端组件、正式验收与合并回归记录审查 |
| 评审范围 | 阶段1～7及Stage 6.1；7C、阶段8、阶段9仅作后续方向评估 |

本报告将项目会话中的总体架构评审整理为可在仓库持续维护的 Markdown，保留评审结论、图表、风险优先级及源码依据。复杂总体架构提供独立 SVG 源码，同时保留 Mermaid 表达；其余流程图使用标准 Mermaid fenced 代码块。图中的未来能力均为建议，而非已交付事实。本次文档发布不构成任何后续阶段的开工批准，不改变历史验收及治理规则。

正式依据：[Stage 7结项报告](development/review/stage-07/closeout/README.md)、[负责人准入记录](development/review/stage-07/closeout/owner-admission.json)、[最终验收摘要](development/review/stage-07/closeout/final-acceptance-summary.json)、[合并后回归](development/review/stage-07/closeout/integration-results.json)、[Stage 6.1结项](development/review/stage-06-1/closeout/README.md)。

## 目录

1. 总体评审结论
2. 实际工程建设规模
3. 当前系统总体架构
4. 推演内核
5. 动态本体与对象 Action
6. 智能体架构与自然语言理解
7. 知识图谱研判通用性
8. 业务指标与方案比较
9. 数据持久化与性能
10. 外部知识图谱及 MCP 集成
11. 权限与生产安全
12. 前端及工程可维护性
13. 模型配置冻结与可复现性
14. 架构风险及改进优先级
15. 7C、阶段8、阶段9建设评估
16. 后续建设路线
17. 最终结论及评审边界

## 一、总体评审结论

GASS 当前整体架构方向合理，核心技术路线不需要推倒重来。已形成以下值得长期保留的基础：

- 真实知识图谱与虚拟推演世界隔离。
- 智能体负责研判及行动决策，确定性引擎负责实际执行。
- 动态本体、声明式对象 Action、统一状态提交。
- 独立模拟时钟、事件传播、历史回放及分支推演。
- 业务结论关联实际查询、状态变化、收据及因果证据。

**当前产品更准确的定位，是已具备较完整推演内核和业务交互能力的专业推演平台原型，而非已经具备任意领域自主推演能力的成熟通用产品。**

差距主要在真实模型能力、业务语义泛化、实际知识图谱集成、应用级用户权限及规模化运行，而不是智能体数量。

| 能力 | 五级定性评价 | 说明 |
|---|---:|---|
| 推演内核及状态一致性 | 5 | 核心机制较成熟 |
| 事件驱动及历史回放 | 5 | 已形成持久化调度与分支机制 |
| 知识图谱研判及证据 | 4 | 基础扎实，业务语义存在限制 |
| 业务指标及方案评价 | 4 | 已形成确定性评价闭环 |
| 可视化工作台 | 4 | 已具备专业产品形态 |
| 动态本体业务泛化 | 3 | 需要继续增强 |
| 自然语言目标理解 | 2 | 仍受有限语法约束 |
| 真实 LLM 及业务 MCP 联调 | 2 | 尚未充分验证 |
| 多用户生产环境能力 | 2 | 需专项完善 |
| 大规模推演及批量实验 | 2 | 尚需建设 |

以上为静态源码与建设成果的相对成熟度判断，不是性能实测评分、生产认证或正式验收分数。

**建议暂不启动阶段8和阶段9，优先开展真实业务验证及通用业务语义增强。**

## 二、实际工程建设规模

基于固定基线 Git Tree 统计：

| 项目 | 实际数量 |
|---|---:|
| 生产 Java 文件 | 101 |
| 后端测试 Java 文件 | 42 |
| Vue 组件 | 30 |
| 非测试 TypeScript 文件（frontend/src） | 16 |
| TypeScript 测试文件 | 27 |
| Flyway 数据库迁移 | 18（V1～V18） |
| 正式通过后端测试 | 238 |
| 正式通过前端测试 | 131 |
| 历史原样回归 | 110 |
| 类型化历史证明 | 36 |

测试文件数量与测试方法数量是不同统计口径。测试结果取自正式独立验收及合并后回归记录，本次架构评审未重新运行。

| 层次 | 实际技术栈 |
|---|---|
| Java | JDK 21 |
| 后端 | Spring Boot 4.1.2、Maven |
| 智能体 | AgentScope Java 2.0.5 |
| 表达式 | CEL-Java 0.15.0 |
| 图算法 | JGraphT 1.5.2 |
| 存储 | SQLite、Flyway、JDBC；账号使用 JPA |
| 前端 | Vue 3、TypeScript、Pinia、Vue Router |
| 图谱及指标 | Cytoscape、ECharts及前端图表 |
| 通信 | REST + SSE |

保持 Maven 模块依赖 `bootstart → app → common`，没有引入不必要的微服务、消息中间件或外置图数据库。当前产品阶段的技术栈合理。

源码：[backend/pom.xml](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/pom.xml)、[backend/app/pom.xml](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/pom.xml)、[README.md](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/README.md)。

## 三、当前系统总体架构

![GASS 前七阶段总体逻辑架构](design/architecture-review-stage-07/overall-architecture.svg)

> 上图 SVG 为可编辑矢量源码：[overall-architecture.svg](design/architecture-review-stage-07/overall-architecture.svg)。各层是逻辑职责，不代表独立微服务；业务目标及报告为 Stage 7 已有的有限能力，并不意味着任意目标均可解析。下方 Mermaid 为同一架构的便于维护的表达。

```mermaid
flowchart TD
    subgraph UI["业务交互与可视化"]
        W["自然语言目标 / 业务与技术视角"]
        V["研判分析 / 演化推演 / 方案比较"]
    end
    W --> API["REST / SSE / 运行会话"]
    V --> API
    API --> OC["业务目标及契约：ObjectiveContract / EvaluationContract"]
    OC --> M["Master Task Agent"]
    M --> Q["QUERY Worker"]
    M --> A["ACTION Worker"]
    E["ECA规则引擎：确定性传播及研判请求"] -.事件触发.-> M
    Q --> G["授权图谱查询、图算法与目标证明"]
    A --> X["声明式对象Action：CEL、权限、本体约束"]
    E --> X
    X --> C["统一状态提交与持久化调度"]
    C --> S["虚拟知识图谱 / SQLite：快照、事件、收据、队列、分支"]
    G -->|只读| S
    G -->|经授权查询| K["外部知识图谱 / MCP Provider"]
    K -->|候选预览、审批、来源记录| C
    S -->|真实运行证据| B["业务指标、方案评价、因果与证据"]
    B --> R["确定性业务报告及决策支持"]
    R --> UI
```

GASS 已经不再是简单的 Agent + GraphRAG 系统，形成五个互相协作的机制：

| 机制 | 职责 |
|---|---|
| 智能体研判 | 理解问题、查询图谱、提出方案 |
| 虚拟世界 | 保存实际模拟对象及关系状态 |
| 事件演化 | 依据事件和规则推进世界状态 |
| 业务评价 | 独立计算指标和方案效果 |
| 证据解释 | 将实际运行事实组织为业务报告 |

三种驱动机制分别为 Agent-driven、Event-driven 和 Knowledge-driven。主任务智能体及 QUERY/ACTION Worker 是任务执行体系；ECA 为确定性规则引擎，并非 LLM 智能体。阶段9对象自主行为智能体尚未实施。三个工作台视图共用运行内核，新 /#/workbench 与旧 /#/studio 共存。建议保留上述边界，不用更复杂的 Agent 框架替代确定性机制。

## 四、推演内核评审

### 4.1 统一状态提交

`ActionCommitService` 通过事务组织命令幂等检查、状态版本核对、实际状态差异、本体约束验证、快照保存、行动裁定、业务收据和后续事件入队。模型提出的行动不是实际业务效果，只有引擎合法提交才能改变模拟状态。

```mermaid
flowchart TD
    A["智能体 / ECA / 人工提出Action"] --> B["权限、前置条件及业务校验"]
    B --> C{"允许执行？"}
    C -->|否| D["记录拒绝及原因"]
    C -->|是| E["计算候选状态及差异"]
    E --> F["本体及业务约束"]
    F --> G["版本核对、幂等及事务提交"]
    G --> H["实际状态及快照"]
    G --> I["Action收据"]
    G --> J["状态变化及因果事件"]
    G --> K["持久化后续工作"]
```

这一设计是目前架构最有价值的部分之一，应继续作为系统核心。

源码：[ActionCommitService.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/runtime/ActionCommitService.java#L110-L250)、[RunStateRepository.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/runtime/RunStateRepository.java#L301-L338)。

### 4.2 模拟时间、版本、轮次及事件序号

| 维度 | 含义 |
|---|---|
| Simulation Time | 模拟世界中的时间 |
| State Version | 图谱状态实际变更版本 |
| Round | 智能体研判轮次 |
| Event Sequence | 持久化审计顺序 |

一次查询可能产生多个审计事件而不改变图谱版本；同一模拟时刻可以发生多次状态提交和研判。不能用轮次、事件序号或墙钟耗时替代模拟时间。

```mermaid
flowchart LR
    subgraph T["模拟时间（示意）"]
        T0[T0] --> T1[T1] --> T2[T2]
    end
    subgraph V["图谱版本（独立）"]
        V0[v0] --> V1[v1] --> V2[v2] --> V3[v3] --> V4[v4]
    end
    subgraph R["研判轮次（独立）"]
        R1[R1] --> R2[R2] --> R3[R3]
    end
    subgraph E["审计序号（独立）"]
        E1["#1"] --> E2["#2"] --> E3["…"] --> E4["#12"]
    end
```

四行仅为各自单调推进的示意，位置不表示一一对应关系。

`EventClockScheduler`、`DurableReasoning`、`ReasoningRequests`、`RunTerminationPolicy` 已实现持久化事件、研判及终止策略。ECA 有明确资源保护：

| 约束 | 当前源码 |
|---|---:|
| 最大因果深度 | 16 |
| 单次事件最大派生数 | 32 |
| 单运行最大规则工作数 | 512 |
| 每批领取数 | 10 |

历史回放纯读取；进程恢复通过已有队列、收据和研判检查点控制重复效果。未来自动实验、显式任务规划和模拟智能体应直接复用现有状态提交与调度机制，不另建推演内核。

源码：[EventClockScheduler.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/runtime/EventClockScheduler.java)、[EcaRuntime.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/runtime/EcaRuntime.java)、[DurableReasoning.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/runtime/DurableReasoning.java)、[ReasoningRequests.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/runtime/ReasoningRequests.java)、[RunTerminationPolicy.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/runtime/RunTerminationPolicy.java)。

## 五、动态本体与对象 Action 评审

### 5.1 已实现的通用性

对象 Action 采用对象类型绑定、参数定义、CEL 前置条件、声明式执行步骤、权限及可见范围、草稿/发布/绑定/运行冻结版本。这一方向与动态本体知识图谱适配良好。

```mermaid
flowchart LR
    T["对象类型"] --> A["Action定义与版本"]
    A --> P["参数及前置条件"]
    A --> S["声明式执行步骤"]
    P --> E["确定性Action引擎"]
    S --> E
    E --> C["统一状态提交"]
    C --> F["模拟世界实际变化"]
```

### 5.2 当前原语限制

`DeclarativeActionEngine` 实际注册三个核心原语：

| 原语 | 用途 |
|---|---|
| SET_PROPERTY | 修改对象属性 |
| DISABLE_RELATIONS | 禁用满足条件的关系 |
| TRANSFER_MONEY | 精确模拟资金转移 |

| 未来业务操作 | 当前能力 |
|---|---|
| 修改设备运行状态 | 支持 |
| 禁止共享等关系失效 | 支持 |
| 银行资金转移 | 支持 |
| 任意新建业务对象 | 需要进一步核对及扩展 |
| 任意创建新关系 | 尚缺通用原语 |
| 删除对象及级联约束 | 尚缺通用原语 |
| 复杂资源分配、消耗及恢复 | 需要领域约束或额外原语 |

外部知识导入及银行交易生成能够产生对象，不等同于已有任意对象创建 Action。建议按真实业务需要逐步增加受控原语，避免建设无约束的脚本执行环境；不能让模型直接生成并执行任意 Java/Python/SQL 修改图谱。

源码：[DeclarativeActionEngine.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/action/DeclarativeActionEngine.java)、[ActionLibraryService.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/action/library/ActionLibraryService.java)、[OntologyConstraints.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/state/OntologyConstraints.java)；配套[声明式Action](DECLARATIVE_ACTIONS.md)。

## 六、智能体架构与自然语言理解评审

### 6.1 已有真实智能体运行框架

实际使用 AgentScope `ReActAgent`、`SubAgentTool`、`Toolkit`；Master 委派查询和行动任务，并具备并发限制、预算、超时、取消及真实行动证据记录。框架真实存在，不只是演示 UI。

但真实框架能够运行，不代表真实 LLM 已能稳定处理不同领域复杂目标。

### 6.2 自然语言理解仍依赖有限规则语法

`BusinessObjectiveLanguage.java` 存在多组意图识别正则：

| 规则 | 业务意图 |
|---|---|
| PATH_QUERY | 路径分析 |
| IMPACT_QUERY | 传播范围及干预影响 |
| DISCOVERY_QUERY | 替代资源发现 |
| FUNDS | 资金及余额变化 |
| COMPARE_PAIR | 启用与不启用对照 |
| STATE_QUESTION | 状态恢复及达成判断 |
| COUNT_QUERY | 对象数量统计 |

规则有利于确定性校验和测试，却限制自然语言泛化。以下是建议真实验证的语义变体，不是已执行的失败用例：

| 用户目标 | 所需业务能力 |
|---|---|
| 设备B故障后，有什么处理方案？ | 替代资源发现 |
| B不能用了，怎么保证下游业务不中断？ | 依赖及恢复方案 |
| 现在的设备还能支撑哪些业务？ | 服务能力和影响范围 |
| 不增加设备的情况下恢复生产 | 资源约束下的方案发现 |
| 哪些备用设备满足当前负载？ | 属性、容量和约束匹配 |

### 6.3 真实模型目标理解的实际限制

`ObjectiveDraftService.businessReading()` 使用受限本地 HTTP 模型路径，仅支持特定回环地址，模型主要返回预定义意图类型。后续对象绑定和评价结构仍由确定性规则生成。普通 AgentScope 推演模型已支持 OpenAI 兼容接口，但这不意味着新增目标理解路径已经能直接使用任意真实外部 LLM。

### 6.4 建议增强方向

```mermaid
flowchart TD
    U["自然语言业务目标"] --> P["确定性解析：已知意图、回退"]
    U --> L["真实LLM：结构化目标提案（建议增强）"]
    O["动态本体及业务能力目录"] --> P
    O --> L
    P --> C["确定性对象绑定、权限、指标及契约校验"]
    L --> C
    C --> D{"是否充分明确"}
    D -->|否| Q["业务澄清"]
    Q --> U
    D -->|是| F["用户确认"]
    F --> K["冻结业务契约"]
    K --> E["复用现有推演内核"]
```

不需要删除现有确定性规则，应使其成为辅助及回退机制；模型提案不得成为事实和业务判定权威。

源码：[HierarchicalCoordinator.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/agent/HierarchicalCoordinator.java)、[ModelInvocationGuard.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/agent/ModelInvocationGuard.java)、[AgentScopeDecisionProvider.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/agent/AgentScopeDecisionProvider.java)、[BusinessObjectiveLanguage.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/evaluation/BusinessObjectiveLanguage.java)、[ObjectiveDraftService.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/evaluation/ObjectiveDraftService.java)、[BusinessObjectiveService.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/runtime/BusinessObjectiveService.java)。

## 七、知识图谱研判通用性评审

### 7.1 图算法能力

| 能力 | 现状 |
|---|---|
| 对象及属性查询、多跳、关联子图 | 已实现 |
| 最短路径 | 有向 BFS |
| 按对象类型路径排名 | 有界简单路径搜索 |
| 度数、介数中心性 | 已实现 |
| 桥接候选 | 基于介数等结构特征，不等同于业务效果 |
| 替代资源发现 | 明确业务关系语义查询 |
| 任意图模式匹配 | 尚未完整实现 |
| 复杂业务约束搜索 | 尚未完整实现 |

`GraphQueries` 路径排名最多访问50,000个路径前缀，保留搜索截断和完整性标记。图谱结构可达性、中心性和实际 ECA 传播或干预效果必须区分。

### 7.2 替代资源发现仍依赖固定语义编码

Stage 7 已经消除对固定对象名称、ID 的依赖，但 `ReplacementOptions.java` 实际依赖以下编码：

| 语义 | 实际编码 |
|---|---|
| 替代关系 | SUBSTITUTES_FOR |
| 依赖关系 | DEPENDS_ON |
| 状态属性 | status |
| 可用状态 | STANDBY、READY、AVAILABLE |
| 故障状态 | DOWN、FAILED、FAULTED、UNAVAILABLE、STOPPED、OFFLINE |

`SchemeValidationService` 还通过声明式 SET_PROPERTY 操作及特定目标状态判别可实施的启用 Action。因此，**对象名称通用性已增强，但本体业务语义仍不是完全动态的。**

```mermaid
flowchart LR
    subgraph Now["当前"]
        A["固定关系编码及status值"] --> B["Java识别内置语义"] --> C["发现实际候选对象"]
    end
    subgraph Future["建议后续方向"]
        D["领域动态本体"] --> E["可配置业务语义映射"] --> F["通用证据及方案发现"]
    end
```

建议轻量扩展本体业务语义映射，优先利用现有动态本体，配置可验证、可冻结，不重建本体管理平台。

| 语义 | 可配置的实际领域定义示例 |
|---|---|
| 依赖关系 | DEPENDS_ON、业务依赖 |
| 替代关系 | CAN_REPLACE、BACKUP_FOR、可替换 |
| 状态属性 | status、operationState |
| 故障状态 | DOWN、异常、不可用 |
| 可用状态 | READY、空闲、备用 |
| 启用行动 | 已发布对象Action及其参数 |
| 恢复条件 | 实际业务约束与指标 |

源码：[GraphQueries.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/graph/GraphQueries.java)、[RunGraphReadService.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/graph/RunGraphReadService.java)、[ReplacementOptions.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/graph/ReplacementOptions.java)、[SchemeValidationService.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/runtime/SchemeValidationService.java#L182-L280)、[ObjectiveProof.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/evidence/ObjectiveProof.java)。

## 八、业务指标及方案比较评审

### 8.1 指标评价体系

`EvaluationMetrics` 支持 COUNT、SUM、AVG、MAX、RATIO，观察方式 SNAPSHOT、FINAL、EVER、DURATION；处理缺失数据、分组、精度、单位及知识导入变化。旧 CEL 判定、文字目标证明与新增业务指标独立。

示例：一次模拟故障曾影响4个对象，结束前3个恢复，则曾受影响4、仍受影响1、已恢复3（假定对象域一致且实际恢复有证据）。该示例只解释指标语义，不是实测结果。

### 8.2 方案可比性

`SchemeComparisonService` 实际核对共同父切点、初始图谱、冻结场景/世界、规则、评价契约、观察时点、知识导入和覆盖修订、授权范围及外部输入等条件。

支持一个对照运行及最多8个其他方案；只对实际执行且可比的方案计算有效改善及排名，保留失败、未执行、有限可比和不可比结果。尚不具备自动全域搜索。

已验收的传播干预合成场景：T4 时对照、控制A、控制B分别影响4、1、4个对象，控制A在本次已执行可比方案中排名第一，减少3个对象、改善75%。该结论受实际候选集合、评价范围及规则约束，不是现实预测或全局最优。

### 8.3 真实模型实验边界

当前比较服务将评价前出现的 ACTION_REJECTED、MODEL_REQUESTED、EXTERNAL_GRAPH_QUERY 视为执行失败或存在未控制因素，可能导致 LIMITED、不计算改善或排名。此保守设计有助于当前确定性对照实验，但限制真实 LLM 自主决策、多次随机实验的公平比较。后者应在7C按实际实验需求完善。

源码：[EvaluationMetrics.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/evaluation/EvaluationMetrics.java)、[BusinessEvaluationService.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/runtime/BusinessEvaluationService.java)、[SchemeComparisonService.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/runtime/SchemeComparisonService.java#L77-L259)、[SchemeEffects.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/evaluation/SchemeEffects.java)。

## 九、数据持久化与运行性能评审

### 9.1 当前存储

Flyway 已到 V18。世界模板有关系索引，运行采用 JSON 当前状态、完整版本快照、事件和收据等组合，并非将真实图数据库完整复制。

```mermaid
flowchart TD
    W["真实知识图谱 / 世界模板"] -->|按需选择及导入| R["独立模拟运行 state_json"]
    R --> S["simulation_snapshot：版本快照"]
    R --> E["simulation_event / Action收据 / 调度队列"]
    S --> H["历史读取及Fork"]
    E --> H
    H --> F["独立历史分支：继承切点，不重执行旧Action"]
```

优点：部署简单、一致性可控、历史回放明确、分支隔离直观，读取指定版本不必重放全部事件。

### 9.2 静态性能风险及估算

- SQLite WAL、连接池最大连接数1。
- RunService 有较多实例级同步操作。
- 状态变化保存完整 JSON 快照；部分变更事件包含完整 before/after。
- SSE 单线程轮询。
- 授权局部图在内存进行算法计算。
- 场景事件预算上限2000，最大轮次20（不同于状态版本及时间）。

设单份完整图谱 JSON 大小为 \(S\)，状态变化次数为 \(V\)，则完整快照本身近似：

$$
Storage_{\text{snapshot}}\approx(V+1)S
$$

若每次变化事件均保存完整前后状态，则额外事件负载近似：

$$
Storage_{\text{event}}\approx2VS
$$

合计近似：

$$
Storage\approx(3V+1)S
$$

| 单份图谱大小 | 状态变化次数 | 快照估算 | 前后状态事件估算 | 合计 |
|---:|---:|---:|---:|---:|
| 2 MB | 50 | 102 MB | 200 MB | 302 MB |

仅是依据源码存储方式的理论估算，忽略压缩、索引、页开销、其他表及分支复制，不是实测容量或吞吐上限。

### 9.3 是否现在更换数据库

建议暂不切换 PostgreSQL、Delta Lake 或独立图数据库。优先从真实知识图谱中按需提取与业务目标相关的局部世界，不复制百万级真实图谱。

| 方向 | 适用条件 |
|---|---|
| SQLite | 单机、中小规模局部推演、少量并发 |
| PostgreSQL | 实测需要多用户、多运行并发及集中部署 |
| 图谱状态增量存储 | 大图、频繁变化、多分支导致存储压力 |
| Delta Lake | 大规模实验历史及分析 |
| 独立图数据库 | 局部推演确有大规模在线图算法需求 |

后续先实测不同局部图谱规模、并发、分支、SSE和报告读取，再据瓶颈决定存储方案。

源码：[RunStateRepository.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/runtime/RunStateRepository.java)、[ActionCommitService.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/runtime/ActionCommitService.java)、[EventStreamService.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/api/EventStreamService.java)、[RunService.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/runtime/RunService.java)、[WorldService.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/world/WorldService.java)、[application.yml](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/bootstart/src/main/resources/application.yml)、[V2迁移](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/bootstart/src/main/resources/db/migration/V2__simulation_foundation.sql)。

## 十、外部知识图谱及 MCP 集成评审

### 10.1 已有集成设计

`KnowledgeGraphProvider` 抽象外部访问，MCP Provider 由服务端可信注册配置提供。已有固定 Provider、只读工具白名单及声明检查、预算、超时、响应大小限制、禁止重定向、知识候选预览、人工审批、来源与覆盖修订及模拟状态保护。只读声明仍需可信 Provider 及服务端权限保证，不能仅凭工具提示证明上游无写入能力。真实外部业务 MCP 尚未完成专项联调。

### 10.2 与实际知识图谱系统的建议集成

```mermaid
flowchart TD
    K["实际知识图谱：动态本体、对象关系、用户权限"]
    K --> M["只读MCP Endpoint：API Key、搜索、对象、关系扩展"]
    M --> A["GASS适配层：本体映射、授权、来源、候选审批"]
    A --> S["独立虚拟推演世界"]
    S --> Q["智能体研判"]
    S --> X["模拟Action"]
    S --> E["ECA事件演化"]
    X --> S
    E --> S
```

不回写真实知识图谱。当前 Provider 凭证主要来自服务端部署配置；若真实图谱按用户 API Key 与 Endpoint 授权，应设计用户合法权限传递机制，不使所有用户共享过宽的数据权限。真实接入前明确凭证引用、工具白名单、实际数据范围、预算及审计责任。

源码：[KnowledgeProviders.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/knowledge/KnowledgeProviders.java)、[McpKnowledgeGraphProvider.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/knowledge/McpKnowledgeGraphProvider.java)、[KnowledgeExpansionService.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/runtime/KnowledgeExpansionService.java)、[VisibilityPolicy.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/state/VisibilityPolicy.java)。

## 十一、权限与生产安全评审

### 11.1 两种不同的权限

| 层次 | 当前情况 |
|---|---|
| 推演内部智能体权限 | 相对完善：对象可见域、Action、任务继承、知识审批、动态撤权、证据及派生指标 |
| 应用真实用户权限 | 比较基础：登录 Session 已实现，完整资源所有者及多用户隔离尚需完善 |

Stage 7 缺陷 STAGE07-001 属于内部授权变化后前端派生指标失效问题，已正式修复。不能用该修复代替应用多租户权限。

```mermaid
flowchart TD
    U["应用用户：工作空间、角色、数据源权限（需增强）"]
    U --> A["资源访问控制：REST / SSE / 历史 / 报告 / 配置"]
    A --> M["推演内部授权（已有）"]
    M --> Q["Master / QUERY Worker / ACTION Worker"]
    M --> V["对象范围、Action、知识审批、撤权及证据"]
```

### 11.2 多用户资源隔离

实际 `ApiConfiguration` 对业务 API 主要检查 Session 用户名；`SimulationController` 的运行列表、状态、回放及删除等接口直接按运行 ID 访问相应服务；数据库未体现完整的租户/资源所有者模型。当前较适合可信操作员共享管理的局部部署，不应直接认定为生产级多租户隔离。

接入敏感真实业务、多用户共享服务前，建议补充应用级资源隔离、角色权限及负例安全测试。此为静态架构发现，并非推翻历史内部权限验收。

### 11.3 模型配置及凭证管理

AES-GCM 加密保存模型密钥是合理的。但模型 Base URL 可更新且空密钥可能保留旧密钥，环境变量引用主要校验名称格式。真实服务接入前重点检查：

- 模型配置管理权限。
- 可信模型出站白名单及端点与凭证绑定。
- 服务端凭证引用白名单；更换端点不得默认复用不适配凭证。
- 调用与费用预算、日志脱敏及异常处理。

上述是源码风险判断，尚未经多用户安全测试或实际攻击性验证；不描述为已证实生产漏洞。

源码：[ApiConfiguration.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/api/ApiConfiguration.java#L29-L47)、[SimulationController.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/api/SimulationController.java#L269-L375)、[ModelService.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/model/ModelService.java)、[AuthController.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/app/AuthController.java)。

## 十二、前端及工程可维护性评审

保留 Stage 6.1 的五区工作台、三种视图以及 Stage 7 的业务/技术视角。无需重新建设工作台。

核心文件随着功能演进出现职责集中迹象。以下为固定基线 Git Tree 字节数（KiB按1024折算），不是代码质量评分。

| 文件 | 字节数 | KiB（约） |
|---|---:|---:|
| RunStudio.vue | 81,961 | 80.0 |
| RunService.java | 66,656 | 65.1 |
| KnowledgeExpansionService.java | 43,849 | 42.8 |
| BusinessReportService.java | 34,593 | 33.8 |
| HierarchicalCoordinator.java | 33,468 | 32.7 |
| SimulationTypes.java | 33,152 | 32.4 |
| BusinessReport.vue | 28,911 | 28.2 |
| BusinessEvaluationService.java | 28,833 | 28.2 |

RunService 1365行、BusinessReportService 718行、SimulationTypes 732行。文件大小只是维护风险线索。RunStudio 同时协调运行加载、SSE、历史播放、图谱证据、授权、评价、报告及比较；STAGE07-001 的实际出现说明多个读取面板的授权及异步生命周期容易遗漏。

```mermaid
flowchart TD
    W["RunStudio工作台容器（建议定向拆分）"]
    W --> R["运行会话"]
    W --> A["授权及请求生命周期"]
    W --> H["历史快照与回放"]
    W --> G["图谱证据"]
    W --> B["业务评价与报告"]
    W --> C["方案比较交互"]
```

建议根据真实维护需求采用 Vue composable/Pinia 拆分共享生命周期，不提前组织全面重构。保留已修复的 `authorizationEpoch` 及旧请求作废行为，新增面板须复用实际授权失效机制。

源码：[RunStudio.vue](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/frontend/src/components/RunStudio.vue)、[BusinessEvaluationPanel.vue](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/frontend/src/components/BusinessEvaluationPanel.vue#L40-L61)、[BusinessReport.vue](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/frontend/src/components/simulation-workbench/BusinessReport.vue)。

## 十三、模型配置冻结及推演可复现性

世界、场景、Action 及规则具有较好的冻结机制。但 AgentDefinition 保存 modelId，ModelInvocationGuard 建立模型时按 ID 读取当前配置，而 ModelService 支持不改变 ID 的更新。因此已创建的运行在后续重新建立模型调用时，可能使用更新后的配置。

离线回放仍读取已有决策，不等于历史回放失效。运行恢复、分支对照和未来7C需进一步明确模型版本绑定：

| 属性 | 建议 |
|---|---|
| 模型名称、Provider及端点身份 | 冻结或版本绑定 |
| Temperature、Token限制 | 冻结 |
| 系统提示词、工具Schema版本 | 冻结 |
| 业务评价条件 | 保留已有冻结 |
| 凭证 | 安全引用，可独立轮换，不冻结真实密钥内容 |

即便配置和种子相同，也不能保证真实 LLM 重跑输出完全一致。应区别保存实际行动序列的离线回放与重新调用模型的实验。

源码：[SimulationTypes.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/SimulationTypes.java)、[ModelInvocationGuard.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/agent/ModelInvocationGuard.java)、[ModelService.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/model/ModelService.java)、[RunService.java](https://github.com/czhcc/gass/blob/c6313f39d425fce95fd3e80adfb095e80981a16b/backend/app/src/main/java/com/trs/simulation/runtime/RunService.java#L208-L263)。

## 十四、总体架构风险及改进优先级

| 编号 | 问题 | 优先级 | 建议 |
|---|---|---|---|
| AR-01 | 自然语言目标解析依赖有限语法 | P0 | 真实LLM结构化目标理解 |
| AR-02 | 依赖、替代及状态语义固定编码 | P0 | 本体业务语义映射 |
| AR-03 | 真实外部MCP尚未验证 | P0 | 实际知识图谱联调 |
| AR-04 | 应用级用户资源权限较基础 | P0（生产部署前） | 资源所有者及角色授权 |
| AR-05 | 模型端点及凭证绑定需增强 | P0（真实服务接入前） | 可信出站及凭证管理 |
| AR-06 | 模型配置未充分版本冻结 | P1 | 模型版本和运行绑定 |
| AR-07 | 通用Action原语有限 | P1 | 根据实际业务增量扩展 |
| AR-08 | 核心前后端职责集中 | P1 | 按实际问题定向拆分 |
| AR-09 | 全图快照及单连接存储限制 | P1 | 先实测规模、存储、并发 |
| AR-10 | 多方案比较尚非完整实验框架 | P2 | 真实需求明确后实施7C |

这些是架构评审发现及后续建议，**不是重新打开 Stage 7 验收或将风险登记为已确认产品缺陷。** P0生产安全及外部出站建议在相应真实部署/接入前落实或通过明确隔离环境控制；不因此再建专用门禁。

## 十五、7C、阶段8及阶段9建设评估

### 15.1 7C：多方案自动实验

未来有价值，例如在实际允许的干预候选中选择成本较低且能显著减少模拟传播影响的方案。应先通过真实业务确定候选域、组合约束、执行成本、预算和评价目标。

```mermaid
flowchart TD
    O["业务目标及约束"] --> C["生成有限候选方案"]
    C --> V["合法性、权限、预算校验"]
    V --> F["基于共同切点创建实验分支"]
    F --> S["复用现有推演内核"]
    S --> M["确定性业务指标"]
    M --> R["方案可比性、统计及有限排名"]
    R --> B["业务建议及不确定性"]
```

不建设独立实验推演内核；未执行、失败、不可比及预算耗尽样本应保留，不能宣称未经验证的全局最优。7C 当前按原批准延期。

### 15.2 阶段8：显式智能体任务规划

当前不建议立即开发。Master + Worker + ReAct + 持久化研判请求已经能处理一定复杂度的任务。以下实际现象出现后，再决定最小增强：

| 实际问题 | 可能需要的能力 |
|---|---|
| 重复查询 | 任务去重、显式依赖 |
| 多步骤遗漏 | 任务计划 |
| 执行顺序错误 | DAG 依赖 |
| 状态变化导致任务失效 | 重规划 |
| 长时任务难恢复 | 计划检查点 |

不为理论架构完整性提前建设规划引擎。

### 15.3 阶段9：模拟智能体

设备故障、部分信息传播、资金变化及交通故障可通过 ECA 和对象 Action 进行确定性演化。只有人员自主传播、驾驶员路径选择、企业自主决策等确需对象自主行为的场景，才引入模拟智能体；仍复用已有调度和 Action，不创建第二套世界。

## 十六、建议后续建设路线

```mermaid
flowchart TD
    A["时期一：阶段1～7核心产品（已结项）"]
    A --> B["时期二：真实业务验证（建议）"]
    B --> L["真实LLM：自然语言与自主工具选择"]
    B --> K["实际图谱MCP：本体语义及权限"]
    B --> U["人工业务测试及安全边界"]
    L --> E["根据实际问题定向增强"]
    K --> E
    U --> E
    E --> C{"实际业务需求与瓶颈"}
    C -->|多方案搜索| S["7C（待授权）"]
    C -->|任务复杂度| P["阶段8（待授权）"]
    C -->|对象自主行为| M["阶段9（待授权）"]
```

建议命名为 **GASS 真实业务验证与通用化增强专项**，作为阶段7后的独立里程碑，不直接定为 Stage 8。

| 批次 | 目标 |
|---|---|
| A | 真实LLM运行四种已有业务场景，验证不同表达及自主工具选择 |
| B | 受权接入实际知识图谱MCP，核查本体、身份、字段及权限边界 |
| C | 验证不同本体、对象、业务语言和未预置答案的通用性 |
| D | 根据实际发现的问题定向修复或完善 |
| E | 人工业务体验及生产安全边界评估，明确是否需要7C/8/9 |

先验证，再确定需要开发什么。真实模型/业务MCP端点、凭证引用、数据范围、出站和费用需负责人另行批准；真实敏感数据接入及多用户部署应先明确安全条件。现有 V4.0 简化治理保持，不重新建设自动门禁或证据平台。

## 十七、最终评审结论及边界

| 维度 | 结论 |
|---|---|
| 总体技术架构 | 合理，保留 |
| AgentScope路线 | 合理，暂不替换 |
| 动态本体与对象Action | 正确，需增强业务泛化 |
| ECA及确定性推演 | 已形成核心能力 |
| 历史回放及分支 | 已形成核心能力 |
| 指标与方案评价 | 已具备实用基础 |
| 专业工作台 | 无需重建 |
| 自然语言理解 | 需真实模型验证和增强 |
| 外部知识图谱集成 | 设计合理，真实联调不足 |
| 应用用户安全 | 生产部署前需完善 |
| 存储及并发规模 | 先实测，暂不换库 |
| 7C | 实际业务需要明确后启动 |
| 阶段8、9 | 暂缓 |

GASS 当前最需要增强的是智能体与动态本体、业务语义、真实知识图谱的结合，而非智能体数量。实际知识图谱提供对象、关系、状态、能力、操作、依赖和评价语义；GASS 将这些知识转化为研判、模拟干预、世界演化及决策依据，同时保留真实数据与模拟状态的边界。

### 正式结项事实及能力边界

阶段1～7及6.1已经正式准入。Stage 7 第二次验收 PASSED、负责人 APPROVED；38/38适用必验、151/151历史适用检查、355/355适用关联、65/65冻结变体、Stage 6.1专项27/27；STAGE07-001 正式关闭，无开放重大缺陷。6项7C条件和3项历史条件按原批准不适用。阶段6原自动门禁 BLOCKED、退出码2及 nextStageAllowed=false 原样保留，不否定其后来独立验收及负责人准入。

7C 自动批量实验、自动干预搜索、全局最优干预、完整图模式及洗钱检测、真实外部LLM及业务MCP专项联调、阶段8显式规划和阶段9模拟智能体均未交付或未完成相应验证。模拟结论不是现实预测事实。

### 本次评审边界

本次评审读取固定 GitHub 工程树、关键生产源码、数据库迁移、前端组件、正式结项及回归报告，重点审查推演、目标理解、Action、权限、指标、报告、模型及 MCP。未逐行检查全部101个生产Java文件，未重新编译运行整个工程，未执行性能压测、多用户安全专项测试或真实外部 LLM/MCP 联调，未读取本机私有原始证据归档。生产安全、泛化与性能结论是静态评审风险及待验证事项，不冒充实测缺陷。文件大小及成熟度只是评审线索。

本次发布只新增本报告及总体架构 SVG，不修改业务代码、测试、迁移、配置、门禁、历史验收文件或全局指南，不启动任何后续开发阶段。
