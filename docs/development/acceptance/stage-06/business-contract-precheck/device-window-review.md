# 第六阶段设备前态采集定向复验

**前态采集修复通过。第一层草案为 `READY_FOR_OWNER_APPROVAL`。** 固定候选 `6e35ba3cbbf98395efb6d10c3029e453784a04fd`，对照已独立验证的事件候选 `879110c4ca9a4dab42dafd6a69b7b53cf279e378`。草案 SHA-256 为 `ba5573d9f7c71a7a86f46a0eb1d624de4a7eaa47a5ea54c77618bf03d2a260d2`。 [可信候选及保护摘要](device-window-baseline-proposal.json) · [最终草案](../business-contract.draft.json)

## 实测

独立 Reviewer 从固定候选导出 Git blob，并在隔离目录运行现有基线应用、Chrome 及完整设备 Stage Gate CLI。独立驱动通过已有 `begin/ready/checkpoint` 协议，在业务操作前声明各自运行。受保护观察器对该运行执行实际认证 GET，并在读取前后独立采集 SQLite 读点。门禁核对窗口顺序、运行身份、状态版本、模拟时点及前态对应的完整原始事件前缀。

| 场景 | 实际结果 |
| --- | --- |
| 首窗 `workbench` | 运行 `c6f7d9d2-7f69-4555-b071-37d7193b1d58`。前态观测序号 7，导航序号 16。逻辑时点 T0，状态 v0→v1，持久事件位置 2→6。 |
| 切换 `workbench-reload` | 运行 `efa8be57-12fb-4099-9cd6-43a6b65d37f3`。前态观测序号 185，导航序号 196。逻辑时点 T0，状态 v0→v1，持久事件位置 2→6。 |
| 错误对照 | 首窗缺前态、第二窗借用第一窗前态、篡改 SQLite 日志摘要、裁剪状态报告、走正式入口及伪替换独立批准均退出 1。 |

两运行完整隔离 CLI 正例退出 0，`nextStageAllowed=false`。原精确设备隔离 CLI 回归同为退出 0 且无正式准入。门禁全量 101 项通过，原 100 项测试方法保留，新增前态身份、位置、前后版本及 SQLite 对账的定向测试。独立保护预检通过 1 个正例并拒绝 158 个反例，包含逐项删减 151 个必保项和改写冻结业务预期、顺序、状态或批准记录。

Reviewer 使用候选工具离线复验了两份已归档的原普通浏览器证据，两份均通过。对本轮窗口另核对现有两组前态，并在内存中验证前态迟到、错误地址、HTTP 401、错误 SQLite 前缀以及前态版本超前均被拒绝。

[证据索引](device-window-evidence/index.json) · [完整 CLI 正例](device-window-evidence/cli-positive.json) · [首窗缺前态拒绝](device-window-evidence/cli-device-missing-before.json) · [跨运行前态拒绝](device-window-evidence/cli-device-foreign-before.json) · [原始前后态和事件](device-window-evidence/stage6-device-e2e/cycle-1/state.json)

## 草案核对

独立 Reviewer 于 `2026-12-01T15:41:49.013624+08:00` 核对最终草案和全部 18 个受保护 Git blob。原 154 项检查及通过标准、358 条验证关联、65 个变体、151 项适用和 3 项不适用、已批预算、12 项关键事件及两项精确匹配均保留。448 个执行绑定路径保持，正式设备驱动和实际运行 ID 留到相应检查点。专项使用已发布基线运行两个独立验证场景，6C 正式业务场景随实际开发验收。

等待项目负责人确认可信版本和正式基线、批准并冻结第一层及明确授权 6A。本次未生成正式冻结文件或开工记录。 [最终审批材料](owner-decisions.md)
