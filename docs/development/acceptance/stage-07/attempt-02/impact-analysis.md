# Stage 7 第二次候选差异及影响分析

失败候选 5ddf92432a1ea10c2128a144bdf614084f45d123。正式复验候选 d6422a98651239c6b03b037f2f394266e0088803。交接提交 6a29ce484e5b6724af94f9e6df1cd8725ed8d841。

产品差异仅及三个前端文件。正式候选至交接只修改进度与候选登记，新增修复交接和开发证据索引。后端、数据库迁移、运行配置、锁文件、依赖、原场景夹具及冻结清单的实际 Git 差异为空。 [候选与交接核对](target/impact-audit.json) · [实际补丁](target/fix-diff.patch) · [冻结和批准审计](target/input-audit.json)

| 文件 | 实际变化及验证边界 |
| --- | --- |
| frontend/src/components/RunStudio.vue | 从当前运行已接收的撤权和图谱扩展事件取授权序号，并将其传给评价面板。历史业务报告保留原有等价筛选，实时报告仍用事件序号。主体 DOM 与布局不变。 |
| frontend/src/components/BusinessEvaluationPanel.vue | 将授权序号加入既有读取上下文。变更时作废旧请求和旧结果，在原运行、事件与图谱版本重读。响应仅能在当前且未取消的读取中提交。无隐藏面板、清零或禁用读取改动。 |
| frontend/src/SimulationWorkbench.test.ts | 增加已显示、尚未到达两种同坐标撤权集成用例。断言合法新结果、事件范围、迟到旧值拒绝及读取取消。原测试断言无删除或弱化。 |

G-09、S7-23 和所有共享读取表面实跑。实际包括独立评价面板普通／迟到撤权、报告及报告指标、真实迟到比较、证据高亮、历史与当前、运行／分支切换、同页 SSE、同库恢复及新版与原 Studio 路由。每个新执行记录绑定当前候选和真实运行。 [独立缺陷证据](STAGE07-001-verification.json) · [切换测试](target/branch-switch-late/02-switch-before-release.json) · [工作台](target/stage61-layout/judgements.json)

7A 自然语言及替代发现、7B 设备和传播方案、7D 四景报告全部补做候选实测。两个视口的实际报告表达和操作、独立复算以及原四景业务结果保持一致。涉及原授权搜索正反例、老后端、审批与前置阶段中不受该读取影响的精确断言，使用带 SHA-256 的首次正式独立证据。没有将首轮通过直接批量套用于新候选。 [自然语言](target/natural-language-original/judgements.json) · [替代发现](target/replacement/judgements.json) · [两视口](target/four-1440/judgements.json) · [双视口1920](target/four-1920/judgements.json) · [独立复算](target/independent-four-reconciliation.json) · [逐条引用与实跑](cumulative-regression-coverage.json)

原负责人签认与候选及记录时间绑定。页面外观、四景业务结论和普通路径保持一致，修复确实改变已打开评价面板在撤权后的实际交互。冻结执行计划要求负责人亲自操作准确候选。需要补签受影响的历史评价面板及其分支对照。S61-G03 与 S7-25 由同一局部确认决定。 [局部负责人材料](owner-confirmation/README.md)
