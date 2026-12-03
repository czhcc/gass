# GASS 第六阶段第一次正式独立验收补充执行

**修订机制下正式独立验收 PASSED，建议项目负责人批准第六阶段正式准入。** 首轮 36 项 BLOCKED 全部闭合。原自动门禁保持 BLOCKED，实际退出码 2，`nextStageAllowed=false`。正式准入仍待负责人单独决定。

- 正式候选 `42d4ac9218f1a16a832adc460f6266c5cb8c93b9`。
- 正式业务基线 `5f516fb155353dcd02ff1ec3d6d8c4fca97e3f11`。
- 第一层冻结提交 `78c45813ef1f356bf915c3d1df851342fb5952f0`，SHA-256 `0005ce0841a1203755946da300cc2b2e3a014c09b54c2ed39dc8c0eee51dfcc4`。
- 修订第二层冻结提交 `63a575bb015af80134cb2979f6bd3532823adbe1`，SHA-256 `a1e7bf08177fa11bebfa509f3093156706b54336130aeae468d326741edc8ba3`。
- 首轮已独立核对候选仓库外负责人批准原件，SHA-256 `001fbe5c9a641f0b4ac00f3110e254b37f78d740e3f39b83a48aa03e81893aab`。本轮复核了首轮报告、结果、索引及原门禁报告文件的摘要，重算 593 份首轮原始证据。补充执行权限有单独记录。 [补充授权记录](supplemental-authorization.json)

## 完整结果

| 冻结范围 | PASSED | FAILED | BLOCKED | NOT_APPLICABLE |
| --- | ---: | ---: | ---: | ---: |
| A 类检查 | 123 | 0 | 0 | 0 |
| B 类检查 | 28 | 0 | 0 | 0 |
| 批准不适用 | 0 | 0 | 0 | 3 |
| 原验证关联 | 355 | 0 | 0 | 3 |
| 原场景变体 | 65 | 0 | 0 | 0 |

首轮通过的 115 项以同一 SHA、冻结契约与可核对原始证据继续使用。原批准的 S5-C01、S6-C01、S6-C02 保持不适用。恢复的 36 项分为 1 项独立执行环境问题、10 项验收辅助工具兼容问题、25 项原始证据不足。部分 B 类窗口同时有旧转发器或自动采集时序兼容问题。未确认实际业务缺陷，无开放重大问题。 [逐项阻塞处理](blocked-check-dispositions.json) · [完整 154 项结果](result.json)

## B 类实测

- 工作台 46 窗和设备 14 窗逐项具备证据。使用真实 Chromium、实际候选后端和前端构建产物，逐窗记录候选 SHA、服务地址与 PID、浏览器帧、DOM、截图、实际转发 HTTP/SSE 及 SQLite 状态。58 窗由本轮新采集，两个 T0/v0 空图窗口复用首轮同候选原始证据。首轮四条跨 JVM 恢复断言和本轮业务窗口分别保留，恢复断言仍在同一浏览器会话、同一运行及同一隔离数据库内核对。 [冻结窗口覆盖](browser-window-coverage.json)
- E2E-O 在同一恢复连接收到最终持久事件，DOM 时间线去重并恢复顺序。读取跨图谱提交时，保留了原请求、响应和完整事件，按实际提交逐笔对账，响应与独立 SQLite 取点一致。S6-34 切换运行时，延迟释放的旧运行响应未污染当前窗口，撤销记录在旧运行 SQLite 中复核。S6-38 核对了实际断开、续流、版本、末态和 Action 唯一性。 [E2E-O 对账](target/e2e-o-terminal-reconciliation.json) · [S6-34 对账](target/stable-points-aw22-confirmed.json) · [S6-38 对账](target/stable-points-aw27.json)
- E2E-N 与 S6-36 各自同切点子运行完整保留 80 条原始事件。三条恢复记忆逐条对应父切点前的任务或研判报告。实际 SQLite 观测到同一子运行 lease 在序列 8 分配，持久请求在序列 34 完成并清除 lease。各有三张唯一 Action 收据。原 T1 因果和 T2 待办、T3 范围证明、最终 T3/v6 及不干预对照均核验。只在批准的两个同切点场景应用已有有限解释。 [E2E-N 分支对账](target/fork-review-leaseN.json) · [S6-36 分支对账](target/fork-review-lease36.json)
- 原浏览器驱动、旧转发器拒绝及取点失败日志均保留。补采使用登记的辅助取证代理和独立驱动，E2E-O 仅在原业务动作完成后等待真实末帧才触发观测。自动审批拒绝过一项将首窗边界设为 -1 的复核提案。实际复核采用原受保护实现的首窗起点 0，检查真实导航、帧、顺序和会话边界。所有冻结浏览器场景和原业务断言均有对应判断。 [辅助执行脚本](drivers/) · [证据索引](evidence-index.json)

## A 类补充核验

- 前端冻结安装原执行退出 1。按本轮授权，使用现有内容缓存、隔离的可写索引及完整性校验，在两份干净检出实际执行 `pnpm install --frozen-lockfile --offline`，两次退出 0。三份源码检出的原锁文件和 `package.json` SHA-256 分别相同。新安装依赖下 Vitest 97 项和生产构建实际通过。 [锁文件及依赖完整性](target/offline-install-lock-identity.json) · [命令和结果](target/frontend-offline/commands.json)
- 阶段二获批候选、正式业务基线和正式候选均由实际 JVM 生成轨迹，额外复现了阶段二原基线对照。阶段二获批归档比较器核验原审计新增语义，差异为 0。第六阶段冻结录入的另一原比较器仍在同阶段输入上真实退出 1，其对新增字段的固定前提与本轮正式基线不符。正式业务基线开工前已有 `effectiveArguments`，实际基线和候选各对账 16 次查询。第六阶段比较器在同批真实轨迹的差异为 0，六个独立负例均拒绝。阶段二原两项缺陷在历史拒绝候选用原夹具复现，在阶段二获批候选和本轮正式候选通过。 [实际字段来源](target/historical-field-origin.json) · [阶段二真实对照](target/historical-http/stage2/stage2-http-analysis.json) · [阶段六同阶段对账](target/http-stage6/comparison.json) · [反向对照](target/http-equivalence-controls/controls.json)
- 首轮候选的干净后端全量为 217 项。本轮在同一提交的隔离副本覆盖原获批迟到 Action 夹具，Maven 218 项均通过，零失败、零错误、零跳过。逐用例对照只多出 `ReviewerStage6LateProposalTest.oldSdkGatewayReceivesAndRejectsTheLateProposal`。无测试遗漏或业务源码差异。Spotless、架构检查、累计 19 条 Maven 命令、原 110 项归档夹具及 36 条类型化历史证明保留首轮有效正式证据。 [后端测试清册差异](target/test-inventory-comparison.json) · [218 项实际执行日志](target/candidate-218-with-approved-overlay.log)

## 正式准入建议

全部 151 项适用必验通过、65 个冻结变体通过，建议负责人明确批准第六阶段正式准入。本轮工作区变更限于补充验收材料，原报告、结果及 593 份证据继续有效。原自动门禁按首轮原件单独保留为 BLOCKED。 [原自动门禁报告](../original-stage-gate-report.json) · [原始证据索引](evidence-index.json)
