# Stage 7 第一次正式独立验收交接

**READY_FOR_FORMAL_REVIEW**

## 候选身份与负责人决定

负责人已确认 7D 四景最终报告及表达优化，结束 Stage 7 主体开发并授权本次交接。正式候选使用已包含最终表达优化的完整提交。

| 项目 | 实际记录 |
| --- | --- |
| 开发分支 | `feat/stage-07-business-evaluation` |
| 正式基线 | `32ef4959c30c60f8c7fc75f493572ea2f32b118e` |
| 业务冻结提交 | `603c171af53e11e48c733195c1ad0102de05a832` |
| 冻结清单 SHA-256 | `8d849f0be40b3494882c8595958d33d44ccee6d76f75b0fc83b1772700199d37` |
| 7A | 替代发现实现 `1a8768ea5820c4b1388bfe4ffd74d80c5a641fbf`、归档 `f687d8a76ce398eda54dd47acd6d979aad6e1e65`、候选可见性最终验证 `67d7442479652a962b87717dd7d3242bf48a1e0f` |
| 7B | 实施 `7dd1430aa4e629824502127007fbce9b54fa2227`、归档 `0d9116bf6edb7ddd72af8b14a2af6984e558947c` |
| 7D | 实施 `c9b698e4ce0e725149fdad99c895c011a3c2e900`、归档 `dbe22f3e1a70b8a975ebf48e76a07ed28bee44fd` |
| 7D 最终表达优化 | 实施 `b2e110e20bfb7f2d39eb4f4d80130231051e1662` |
| 正式候选（含最终优化归档） | `5ddf92432a1ea10c2128a144bdf614084f45d123` |

实际 Git 祖先顺序已核对。从最终优化实施到候选仅增加归档证据和进度文档。正式候选在干净的独立本地检出实测，原开发工作区已有 Stage 6.1 证据和其他文件保留。后续交接提交仅登记 Stage 7 文档及 `PROGRESS.md`，候选仍以 [candidate.json](candidate.json) 绑定，业务源码、测试、配置、依赖锁文件、迁移及复跑夹具按实际 Git 差异核对。

开工批准的仓库外原件位于 `D:/myprog/idea_21/gass-acceptance-authority/stage-07/owner-approval.json`。实测 SHA-256 为 `c6412b8dd659e985b709da24e4a0f2aef4ea30e53294f20e2d09e102b7e0d2dc`，与[仓库副本](owner-approval.json)一致。独立 Session 应直接读取受控原件。S7-25 负责人视觉、交互及报告质量签认留待本次正式候选独立验收期间完成。

## 最终开发自测

以下结果取当前候选的实际复跑。环境为 Windows、JDK 21.0.8、Maven 3.9.16、Node 24.22.1、pnpm 10.34.3、Chromium 158.0.8127.109。使用候选生产前端、Spring Boot Jar、各场景独立 SQLite、AgentScope 的本地确定性协议及本地 MCP。

| 执行 | 实测结果 |
| --- | --- |
| Maven `verify`、Spotless | 退出 0，后端 238 项通过，0 失败、0 错误、0 跳过；保存完整 Surefire XML 和构建日志 |
| 架构检查 | 退出 0，`bootstart → app → common` 模块图符合实际约束 |
| 锁定依赖安装 | `pnpm install --frozen-lockfile --offline` 退出 0 |
| Vitest 全量 | 退出 0，27 个测试文件、129 项通过，保存 JUnit XML 及原始日志 |
| 前端生产构建 | 退出 0，保留原有 Vite 分包大小提示 |
| 原样历史、类型化证明 | 历史驱动退出 0，原样 110 项与类型化 36 项通过；保存区分两个套件的结果 |
| Chromium 实际界面 | 双视口各 6 条实际观察，另有自然语言建场景与实际研判、查询的 Chromium 观察；保留报告文本、截图和业务坐标 |
| 实际产品与权限 | 四景独立实测，设备授权干预、跨 JVM 同库幂等、传播排名、真实本地 MCP 撤权及兄弟分支、历史前后对账；迟到响应另有全量前端的确定性时间注入断言 |

实际命令、退出码、测试方法与报告、截图和原始证据的存放路径均在[最终自测索引](final-selftest-evidence.json)。四景的实际运行和操作入口见[最终自测说明](final-selftest.md)。独立技术结论由 Reviewer 在另一个 Session 基于正式证据生成。

## 验收边界与交接

- [冻结清单](check-manifest.json)包含 G-01～13 与 S7-01～25 共 38 项必验。S7-C01～06 因 7C 延期按原批准不适用。[执行计划](formal-execution-plan.md)给出逐项入口、实际命令及应留证据。
- [原累计回归映射](cumulative-regression-map.json)包含 154 项历史检查，151 项适用、3 项原批准不适用，358 条验证关联及 65 个冻结变体；另有 Stage 6.1 的 27 项专项。完整映射及原输入继续用于正式验收。适用检查的候选实跑或经批准引用需逐项登记。
- Stage 6 原自动门禁历史结果为 **BLOCKED**、退出码 **2**、`nextStageAllowed=false`。Stage 7 依 V4.0 执行既定独立验收与负责人准入。
- 报告采用确定性模板。当前效果限于实际授权图谱、评价时点及已执行可比方案；真实外部 LLM 联调属独立里程碑，真实业务 MCP 也按原批准边界处理。本地模型、本地 MCP、故障、预算及安全检查继续执行。
- 独立 Reviewer 在独立检出复核原始要求和实际证据，在 `attempt-01/` 提交正式报告、逐项结果、累计覆盖及证据。负责人以准确候选完成 S7-25，再按流程分别作正式准入决定。
