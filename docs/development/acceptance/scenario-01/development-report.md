# 场景专项 01 开发自测与交付记录

2026-12-14，分支 `feat/scenario-driven-workbench`。远端 main 开始和交付前复查均为 `02ef7a901acd876e41ec67010b878b8bdd80aa02`。产品与自动化单元测试候选 **1fc773b82eb5c56de1bee20663f442bc41ccd779**。后续仅补交浏览器复现脚本、自测记录及文档。冻结清单 SHA-256 为 `9b26cf3964fcd19c43e7e01996a242e29a84e19fb332df836d284ec979694a90`，批准见 owner-approval.json，限本批开发。历史结论未变更。当前为开发自测，独立验收和负责人实际体验签认尚未进行，未合并或推送。

## 实现及使用

登录后进入“推演配置”。依次检查初始世界、Action、事件和规则、智能体、目标、可视化及创建确认。选 D 后可编辑 availableCapacity 并做独立试算。选择“业务恢复”规则编辑延迟，同时将观察时点设到足够远。创建后打开暂停运行，点击演化推演和计算单步。按状态变更事件定位停机，创建两支，分别保持原状及通过人工角色启用备用。报告从业务视角查看。需要重跑时从工作台复制冻结初态。订单样本使用 backend/bootstart/src/test/resources/fulfillment.json 导入。

| 位置 | 变化 |
| --- | --- |
| backend/app 的 ScenarioSetup、ScenarioSetupController、continuity.json | 事务编排，复用世界、本体、动作发布、规则目录、本地模型、目标解释与评价。业务编码放在模板中 |
| DeclarativeActionEngine、RunService、HistoryService、bootstart V19 | 可见上下文的 CEL 拒绝说明、首次推进提交、切点继承、授权投影、暂停竞争修复 |
| frontend/src 的 Workspace、router、ScenarioEditor、scenario.ts、types.ts | 独立入口，表单及 JSON 导入导出，模板和拷贝隔离，试算与预览 |
| FlowCanvas、RunStudio、ObjectActions、BranchComparison | 受控 SVG 和已有 Cytoscape 共享选择、历史、证据和干预，匹配布局的双支比较 |
| ScenarioSetupTest、ScenarioCanvas.test、Workspace.test、review-fixtures/scenario-01 | 服务级业务变体、投影失效、安全反例、导航和 Chromium 复现 |

完整文件清单见 changed-files.txt。接口及边界见 docs/API.md、docs/ARCHITECTURE.md。候选服务包 SHA-256 为 `5e6963b30933c02c1cf0d922d63ede08f46bd6c8d605e85cc730aa33a5f6f594`。

## 真实观测

以下前缀在证据包 journals.json 对应唯一完整运行 ID。四份业务报告以运行 ID 命名，来源为实际 business-report 接口。父运行 dc54cc5d 初态健康，状态变更依次为 T0 #5、T1 #17、T2 #48。分支事件序号在各自运行内计数。

| 运行 | 观测坐标 | 流程状态 | 停机时长 | 剩余故障 | 评价 |
| --- | --- | --- | ---: | ---: | --- |
| 485ea534 对照 | T3 v3 #15 | 持续停机 | 1 | 2 | 未达到 |
| f4ea5bb1 干预 | T3 v5 #37 | 已恢复 | 1 | 2 | 达到 |
| 7255f62a 容量不足 | T3 v3 #61 | 持续停机 | 1 | 2 | 未达到 |
| 61861712 延迟 2 | T4 v5 #80 | 已恢复 | 2 | 2 | 达到 |

两支共同切点为 dc54cc5d 的 #48。T3 对照时长是截至观察时点的下界，不能据此宣称已节省 1 刻。延迟 2 的事件时钟从 T2 到 T4，期间没有恢复变更，T4 #71 将 STOPPED 变为 RUNNING。没有伪造单独的 T3 采样。80/100 的用户干预实际返回 ACTION_PRECONDITION_FAILED，原文“可用容量 80，低于流程要求 100”，输入和输出状态版本均为 3。

## 逐项开发验证映射

| 项目 | 观测与证据 |
| --- | --- |
| DF-01 | 父运行 A、B 依次故障，C 停机，E 正常。propagated.png、journals.json、ScenarioSetupTest.business |
| DF-02 | 120/100，分支 T2 #11 启用，C 仍停机。T3 #28 恢复。activated.png、restored.png、report.png |
| DF-03 | 80/100 实际拒绝，报告保留拒绝事实。low-trial、low-receipt、low-result 和 run6.log |
| DF-04 | delay-config、delay-result、61861712 报告及事件。100/100 的等号边界亦通过服务测试 |
| DF-05 | 多次从同一冻结副本创建，旧副本保持不变。预检回滚、幂等重试、T0 前切点由 ScenarioSetupTest 验证 |
| DF-V01 | visual、paused、parcel、mapping-graph。订单单画布模式隐藏切换，既有未配置运行使用图谱 |
| DF-V02 | history-flow、history-graph、evidence-flow、evidence-graph。切换前后事件列表相等，历史只读，业务报告定位 T3/v5 #37 |
| DF-V03 | browser.cjs 和 graph.cjs 分别从 SVG 和关联图选 D，图间保留选择并提交。dual-flow、dual-graph、graph-selected、graph-restored |
| DF-V04 | 3523a89d 更换 ID、顺序、默认画布、位置、颜色和字段，原副本不变。invalid.cjs 的 8 项服务端反例均 400，脚本和外链导入被拒绝，缺映射提示见 unmapped.png |
| DF-V05 | 既有动态授权运行 T1/v3 #54，撤权后服务端 canvasScope 为 A/B/C/E，旧评价迟到未恢复，兄弟支保持 3/1。late-1440、late-1920、revocation.log。SVG 的授权投影移除另由组件测试验证，见下文限制 |
| GEN-01 | 3523a89d 反转对象顺序，D 改为 reserve_77，实际启用并恢复。通用引擎不判断示例 ID 或容量常数 |
| GEN-02 | setup 与 order-config 的字段不同，同一编辑器加载两套本体。订单的 payment 和 dispatch 独立于 status |
| GEN-03 | 订单的 ORDER、PARCEL、FULFILLED_BY、不同状态及授权。不存在的字段绑定被拒绝 |
| GEN-04 | 120/100、100/100 接受，80/100、91/103 拒绝。缺值、单位冲突、禁用关系、不可见对象均未通过试算 |
| GEN-05 | 改延迟改变执行刻。订单规则禁用对照的达标数由 1 变成 0 |
| GEN-06 | 仅本地确定性。真实请求事件、受限角色、7A 替代资源反例和权限边界。未验证真实模型自主发现 |
| GEN-07 | 评价目标随观察刻及过滤条件变化。7B 可比性和 7D 尚未到达时点的报告检查 |
| GEN-08 | 四份真实报告与独立读取的评价值逐项相等，7D 四类业务报告及授权夹具实跑 |
| GEN-09 | 隔离副本删除嵌套 app JAR 中 continuity.json。模板请求按预期 409，既有示例请求 200，导入订单后真实创建并推进至 T2，见 removed.log |
| GEN-10 | 28a54ccd 支付后经订单关系释放包裹，关联包裹 READY，无关联包裹 HELD。单独测试限制收银角色及禁用规则 |
| GEN-11 | 两种布局切换前后服务端事件不变，内核与前端组件分离。旧运行回退及缺映射提示 |
| GEN-12 | 颜色 #9922cc、标签改为 status、位置偏移、默认关联图、订单仅流程图均实测 |
| GEN-13 | 同坐标、选中对象及双支比较见 DF-V02、V03，两个版本分别为 v3 和 v5 |
| GEN-14 | 实际状态由 Action 和 ECA 改写。未识别样式显示未知，未访问外部资源 |
| GEN-15 | 手工操作共享对象面板，历史禁用。撤权及投影细分同 DF-V05 |

## 限制和准入

- 草稿通过浏览器编辑及 JSON 导入导出。复杂类型、完整操作程序和部分契约参数仍需使用高级 JSON。仅提供一个内置模板，订单为可导入的独立测试资源。初始输入支持一项授权人工决定。目标解析供参考，评价契约需用户确认。
- 配置仅允许本地模拟模型。未引入真实 LLM、业务 MCP、地图、3D 或自动实验。新配置运行没有开启外部知识扩展。撤权和迟到响应在原有可动态授权运行实测，另测 SVG 更新后的 DOM 移除，尚无在同一真实 SVG 运行里动态撤销外部导入对象的端到端记录。
- 比较针对到达同一冻结评价时点的两支，布局不匹配时提示并回退。没有任意时点对齐插值。生产构建有大分块警告。
- 本记录没有将历史累计映射中的每一条都作为新跑结果，也不替代另会话独立验收。保留原有正式准入要求。
