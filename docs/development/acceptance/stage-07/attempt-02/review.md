# GASS Stage 7 第二次正式独立验收

**技术验收已通过，正式独立验收为 BLOCKED，等待负责人局部签认。** STAGE07-001 独立复验已关闭。G-09 与 S7-23 均通过，未发现新产品缺陷或开放重大缺陷。待负责人对准确候选完成 S7-25 后，再按原规则形成正式结论和准入建议。

| 核对项 | 实际值 |
| --- | --- |
| 正式候选 | `d6422a98651239c6b03b037f2f394266e0088803` |
| 第一次失败候选 | `5ddf92432a1ea10c2128a144bdf614084f45d123` |
| 正式开发基线 | `32ef4959c30c60f8c7fc75f493572ea2f32b118e` |
| 冻结提交 | `603c171af53e11e48c733195c1ad0102de05a832` |
| 冻结清单 SHA-256 | `8d849f0be40b3494882c8595958d33d44ccee6d76f75b0fc83b1772700199d37` |
| 交接提交 | `6a29ce484e5b6724af94f9e6df1cd8725ed8d841` |

正式候选起止工作树均干净。候选到交接只有进度、候选登记和两份修复交接材料变化。后端、原夹具、迁移、配置、依赖和冻结文件无差异。仓库外负责人开工批准原件的摘要与登记一致。开发复测234份产物全部核对摘要，作为修复背景。首轮2,144份、补充477份及最终签认索引29条记录均核对原摘要。 [输入审计](target/input-audit.json) · [影响分析](impact-analysis.md) · [开发证据审计](target/developer-archive-verification.json) · [首轮保全](target/previous-evidence-integrity.json)

## STAGE07-001 独立复验

在新旧候选分开接入真实 Chromium、JVM 和 SQLite。原设备输入、历史坐标、权限范围、旧响应与业务断言逐字复用。新增的取证起步等待历史定位完成再进入业务页。原浏览器采集器在 raw identity 中写入首轮 SHA，实际版本使用候选干净检出、独立运行启动命令和 JAR 摘要绑定。新候选实际 JAR SHA-256 为 `8f144daeeccd344247ecc1f0c7a796b5f63fa533dc633d6c9f07ea7c918f61f8`。 [新旧候选独立证明](STAGE07-001-verification.json)

| 同一历史 T1/v3 #54 | 旧候选 | 新候选 |
| --- | --- | --- |
| 撤权前正常显示 | 3／1 | 3／1 |
| 普通撤权后，同页无手工刷新 | 继续显示3／1，重开才显示2／0 | 自动显示2／0 |
| 服务端已收窄后交付真实旧 HTTP 200 | 旧值3／1恢复 | 原请求已取消，当前继续2／0 |
| 兄弟分支与未完成父运行读取 | 保留旧证据 | 切换后兄弟分支保持3／1及自己的坐标，父运行旧响应交付未覆盖 |

实跑中真实撤权 HTTP、实际 SSE 和 SQLite 记录一致。合法指标可显示并重读。同一坐标撤权没有推进图谱版本。业务报告、报告派生指标、方案比较及排名、历史图谱证据和高亮全部实际经过迟到对照。独立读请求不引入产品写入，分支保持各自授权。 [普通撤权 DOM](target/new-original-ordinary/02-revoke-without-delay-or-interception.json) · [旧响应交付 DOM](target/new-original-late/03-deliver-real-metric-body.json) · [SQLite 与 SSE](target/new-original-late/sqlite-observation.json) · [兄弟分支](target/branch-switch-late/02-switch-before-release.json) · [确认缺陷关闭](defects.json)

## 工程与业务回归

| 工程执行 | 实际结果 |
| --- | --- |
| Maven verify | 238项全通过，失败、错误、跳过均0，退出0 |
| Spotless／架构 | 两项均退出0 |
| pnpm 11.25.0锁定安装／生产构建 | 两项均退出0 |
| Vitest | 131项全通过，失败、错误、跳过均0，退出0 |
| 历史原样与类型化证明 | 110项原样及36项类型化均通过，失败、错误、跳过均0 |

原历史组合命令在同候选的隔离环境完成，包含实际设备、历史审批、恢复、查询证据、权限负例与量化观测。后端模块依赖、前端装包及原测试代码完整。 [Maven日志](target/maven-verify.log) · [Vitest原始结果](target/vitest.xml) · [历史原样](target/engineering/historical/original-junit.log) · [类型化证明](target/typed-proof/assertions.json) · [架构](target/architecture/assertions.json)

7A 实际自然语言入口、替代资源发现与原路由复跑。7B 设备恢复与三个传播方案、7D 四景报告及历史和技术证据定位在两个真实 Chromium 视口通过。独立 SQLite 复算为传播4／1／4、最优路径各2人、CNY 1分和USD 225最小单位。实际同页双 JVM 使用同一库恢复。 [自然语言](target/natural-language-original/judgements.json) · [替代发现](target/replacement/judgements.json) · [1440×900](target/four-1440/judgements.json) · [1920×1080](target/four-1920/judgements.json) · [四景复算](target/independent-four-reconciliation.json) · [双 JVM](target/stage61-restore/restart-http-sqlite.json)

| 累计范围 | 结果 |
| --- | --- |
| 154项历史检查 | 151项适用全部通过，3项原批准不适用 |
| 358条历史验证关联 | 355条适用全部通过，3条不适用 |
| 65个冻结变体 | 全部通过 |
| Stage 6.1专项27项 | 26项通过。S61-G03 随 S7-25 待负责人确认 |

历史验证关联有242条采用当前候选执行或源码复核，1条结合实际执行与经核验的历史引用，112条采用未受影响的原独立证据。冻结变体44个为当前执行、21个为未受影响的原正式证据。历史浏览器原工具曾因 Chromium 拦截 ID 失效、旧 Studio 导航附加运行参数或空图驱动分组失败。采用原批准的独立传输和空图驱动，核对真实浏览器、HTTP/SSE 与 SQLite，保留原工具退出码。 [累计逐条结果](cumulative-regression-coverage.json) · [实际切换重放](target/historical-switch-final-observations.json) · [原空图工作流](target/legacy-empty-runtime/result.json)

## S7-25 局部确认

第一次负责人签认保留在原候选，首次登记时间为2026-12-11 16:21:11.336 +08:00。四景报告内容、布局和普通操作路径保持一致。已打开评价面板的撤权刷新属于实际交互变化，原冻结执行计划要求负责人操作准确候选。本轮确认仅针对这一受影响交互及兄弟分支，S61-G03 与其共用该决定。 [旧签认原件](../attempt-01/supplement-01/final-confirmation/owner-confirmation.json) · [实际候选入口与局部步骤](owner-confirmation/README.md)

## 逐项状态

| 检查 | 状态 | 执行口径 |
| --- | --- | --- |
| G-01 | PASSED | 当前候选执行或源码复核 |
| G-02 | PASSED | 当前候选执行或源码复核 |
| G-03 | PASSED | 当前实测与核定原证据 |
| G-04 | PASSED | 当前实测与核定原证据 |
| G-05 | PASSED | 当前候选执行或源码复核 |
| G-06 | PASSED | 当前候选执行或源码复核 |
| G-07 | PASSED | 当前实测与核定原证据 |
| G-08 | PASSED | 当前实测与核定原证据 |
| G-09 | PASSED | STAGE07-001 同根因复验通过 |
| G-10 | PASSED | 当前实测与核定原证据 |
| G-11 | PASSED | 当前实测与核定原证据 |
| G-12 | PASSED | 当前实测与核定原证据 |
| G-13 | PASSED | 当前候选执行或源码复核 |
| S7-01 | PASSED | 当前实测与核定原证据 |
| S7-02 | PASSED | 当前实测与核定原证据 |
| S7-03 | PASSED | 当前实测与核定原证据 |
| S7-04 | PASSED | 当前实测与核定原证据 |
| S7-05 | PASSED | 当前实测与核定原证据 |
| S7-06 | PASSED | 当前实测与核定原证据 |
| S7-07 | PASSED | 当前实测与核定原证据 |
| S7-08 | PASSED | 当前实测与核定原证据 |
| S7-09 | PASSED | 当前实测与核定原证据 |
| S7-10 | PASSED | 当前实测与核定原证据 |
| S7-11 | PASSED | 当前实测与核定原证据 |
| S7-12 | PASSED | 当前实测与核定原证据 |
| S7-13 | PASSED | 当前实测与核定原证据 |
| S7-14 | PASSED | 当前实测与核定原证据 |
| S7-15 | PASSED | 当前实测与核定原证据 |
| S7-16 | PASSED | 当前实测与核定原证据 |
| S7-17 | PASSED | 当前实测与核定原证据 |
| S7-18 | PASSED | 当前实测与核定原证据 |
| S7-19 | PASSED | 当前实测与核定原证据 |
| S7-20 | PASSED | 当前实测与核定原证据 |
| S7-21 | PASSED | 当前实测与核定原证据 |
| S7-22 | PASSED | 当前实测与核定原证据 |
| S7-23 | PASSED | STAGE07-001 同根因复验通过 |
| S7-24 | PASSED | 当前实测与核定原证据 |
| S7-25 | BLOCKED | 负责人局部签认待完成 |
| S7-C01 | NOT_APPLICABLE | 沿用原批准 |
| S7-C02 | NOT_APPLICABLE | 沿用原批准 |
| S7-C03 | NOT_APPLICABLE | 沿用原批准 |
| S7-C04 | NOT_APPLICABLE | 沿用原批准 |
| S7-C05 | NOT_APPLICABLE | 沿用原批准 |
| S7-C06 | NOT_APPLICABLE | 沿用原批准 |

38项适用必验有37项通过、1项待负责人确认、0项失败。6项7C条件检查按原批准不适用。建议在负责人局部签认后完成正式结论，再由负责人另行决定准入。第六阶段原自动门禁历史状态保持 BLOCKED、退出码2、nextStageAllowed=false。 [结果](result.json) · [缺陷](defects.json) · [证据索引](evidence-index.json)
