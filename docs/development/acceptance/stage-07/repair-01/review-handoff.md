# STAGE07-001 修复与第二次正式独立验收交接

**READY_FOR_REVIEW_ATTEMPT_02**。以下是开发复现、自测及交接记录。正式缺陷状态由独立 Reviewer 复核。

| 项目 | 记录 |
| --- | --- |
| 失败候选 | `5ddf92432a1ea10c2128a144bdf614084f45d123` |
| 修复提交与第二次评审候选 | `d6422a98651239c6b03b037f2f394266e0088803` |
| 正式开发基线 | `32ef4959c30c60f8c7fc75f493572ea2f32b118e` |
| 冻结提交 | `603c171af53e11e48c733195c1ad0102de05a832` |
| 冻结清单 SHA-256 | `8d849f0be40b3494882c8595958d33d44ccee6d76f75b0fc83b1772700199d37` |
| 缺陷 | STAGE07-001 · MAJOR · G-09、S7-23 |

第一次验收首轮 BLOCKED、补充执行和最终 FAILED 保留。首轮最终为 36/38 项通过，G-09、S7-23 因同一缺陷失败。原 S7-25 签认适用于失败候选。 [首轮](../attempt-01/review.md) · [补充执行](../attempt-01/supplement-01/review.md) · [最终结果与缺陷](../attempt-01/supplement-01/final-confirmation/defects.json) · [原 S7-25 签认](../attempt-01/supplement-01/final-confirmation/owner-confirmation.json)

## 原反例及根因

在原候选干净检出使用独立验收的设备种子、实际 HTTP 夹具、Chromium 驱动和原计划。原服务正常打开评价时为 3／1。迟到场景持有真实 HTTP 200 原始响应，执行撤权，在同一 T1/v3 #54 历史坐标再次读取服务端得到 2／0，然后向同一页面交付旧响应。两组 SQLite 撤权记录均为该运行 #70，与实际 Chromium 收到的 SSE 对账一致。原候选的迟到响应未被作废，页面显示 3／1；普通撤权也继续显示 3／1，只有重开面板才显示 2／0。

服务端评价按当前有效读权限投影历史状态，响应为 `Cache-Control: no-store`。客户端问题在于独立面板只以运行、事件序号和图谱版本作为读取上下文。当前授权可以独立于三者变化。由于历史游标保持不动，原有请求防护没有转入新请求，面板同时留住旧聚合与旧请求。报告和图谱证据已接收工作台的授权变更信号，方案效果比较按各运行授权序列订阅。

## 修复与影响范围

- [RunStudio.vue](../../../../../frontend/src/components/RunStudio.vue) 复用实际同运行 SSE／事件补拉中已有的 `EXTERNAL_GRANT_REVOKED` 和 `WORLD_EXPANDED` 序号。历史报告沿用同一授权序号，实时报表沿用原事件进度。
- [BusinessEvaluationPanel.vue](../../../../../frontend/src/components/BusinessEvaluationPanel.vue) 将授权序号纳入读取上下文。上下文变化即清除旧结果、取消旧读取并重新请求原坐标。只有当前、未取消请求的响应可以提交指标、对象、摘要及证据链接。
- [SimulationWorkbench.test.ts](../../../../../frontend/src/SimulationWorkbench.test.ts) 增加普通撤权和旧响应晚于新结果到达两项工作台集成回归。同坐标及其他运行无效通知均有断言。两项在修复代码写入前因收窄后的 DOM 值缺失而失败，修复后通过。
- 业务报告及其指标、方案排名、图谱证据与高亮继续复用原授权失效逻辑，分别重跑实测。业务评价读取不改变历史状态。历史通用世界快照保持原场景访问语义，Agent 查询及派生结果继续受有效授权过滤。未改后端、迁移、权限规则、报告版式或计算契约。

## 新旧候选对照

| 真实 Chromium 观测 | 失败候选 | 修复候选 |
| --- | --- | --- |
| 正常授权面板 | 3／1 | 3／1 |
| 同一 T1/v3 #54 重新读取服务端 | 2／0 | 2／0 |
| 普通撤权后同页面板 | 仍为 3／1 | 自动显示 2／0 |
| 新值显示后交付旧 HTTP 200 | 旧值 3／1 可显示 | 继续显示 2／0，旧请求已取消 |
| 兄弟分支 | 各自保留权限 | 仍显示合法 3／1，SQLite 无兄弟撤权 |
| 切换分支期间旧读取 | — | 切到兄弟分支后再交付父运行响应，保持兄弟分支自己的评价坐标和数据 |

未改动独立验收原脚本或断言。新版本首跑原驱动时，深链接异步定位把面板切回证据页，未进入撤权步骤。有效重跑在执行原计划之前等待实际历史定位结束，再通过正式业务视角入口进入。原步骤及断言逐字复用。原 Chromium 采集器硬编码了首轮候选字符串，各次运行的真实候选、Jar 摘要及隔离运行身份以证据对账为准。 [原始证据索引](evidence-index.json)

报告迟到投递、报告派生指标、方案指标比较、图谱证据迟到投递均已在真实 GASS/Chromium 复跑。方案比较的撤权支维持 2／0，兄弟支维持 3／1。工作台四景业务报告、历史视图和技术证据在 1440×900、1920×1080 两个真实视口复跑。修复影响撤权时的评价刷新及旧证据失效交互，原报告与布局、普通读取和技术视角保持。S7-25 是否针对这段交互追加复核由独立 Reviewer 决定。

## 独立复核执行说明

按 [候选登记](../candidate.json) 检出修复提交，在干净目录执行 [原冻结执行计划](../formal-execution-plan.md)。首轮有效证据与本候选重跑证据分别标识。重点独立执行 G-09、S7-23、原反例和上述同根因正反向场景。

- 原验收种子及驱动位于 `attempt-01/supplement-01/target`。使用 `evaluation-panel-auth-runtime.py` 和 `evaluation-panel-normal-runtime.py` 分别启动隔离 JVM、SQLite 及候选生产前端。各使用对应的原 `evaluation-panel-late-plan.json` 和 `evaluation-panel-normal-stable-plan.json`。按索引归档的 `replay.py` 命令调用，必要时复用历史定位稳定步骤。
- 对照同页的真实旧 HTTP 原字节、撤权提交、SSE、SQLite、新 HTTP 和最末 DOM。旧候选须显示旧值，修复候选须在交付旧响应前后保持合法的收窄值。普通读取、兄弟分支和运行切换分别核对。
- 在候选隔离目录运行 Maven `verify` 含 Spotless、原 jdeps 架构脚本、`pnpm install --frozen-lockfile`、`pnpm test`、`pnpm build` 及原 `review-fixtures/stage-06/run-historical-proof.py`。开发机离线依赖和 Chromium 路径按证据命令配置，执行断言保持一致。

阶段范围、冻结检查及累计映射沿用原版本。阶段 6 原自动门禁历史状态维持 BLOCKED／2／false。未调用真实外部服务。


## 候选全量回归

在修复提交的干净隔离检出运行，后端 238 项，前端 131 项，原样历史 110 项，类型化证明 36 项。各套件均为 0 失败、0 错误、0 跳过。Maven verify、Spotless、架构检查、pnpm 锁定安装及生产构建均退出 0。Chromium 双视口业务回归和受影响权限读取均通过。归档索引绑定本候选、原失败候选及 234 份原始产物。
