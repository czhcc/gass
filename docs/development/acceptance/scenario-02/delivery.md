# 场景专项 02 开发交付与复跑说明

2026-12-14 · 开发自测，等待另一 Work 独立验收。负责人此次批准仅用于冻结及实施。未申请正式准入，未修改 main。

## 版本与证据

| 项 | 标识 |
|---|---|
| 基线 | f841efe7d9de3751f74a0f3961f3a30e0ac10699 |
| 业务批准 | [批准原文及摘要](owner-approval.json)，GitHub 冻结 4ec5b646d093411c461c8c8a5e038d03372c1d0e |
| [冻结清单](check-manifest.json) | 1b2862ed8a5e45ea21a9a5f06451b9701f552fbe1c73c31c0e6d3880d654f13d |
| 开发候选 | ac94599052d81ff94d8416ed9b45df8ab77e4ad9 |
| 候选 Git 树 | c96d846f34a54c599109f41c55af2fef6083e2fb |
| 仓外 GASS-02-evidence.zip | 94eaad9ad827bcd6c1e761ff9ae39830538e97bb6c6f82d609a6ec97985932eb |

[实测命令、退出码、日志摘要和变更清单](execution.json)与[五支结果、收据索引及排名](business-results.json)可直接核对。GitHub 写入使用原提交文件树逐次创建提交，提交元数据不同，保留原始本地提交对象映射。全量和历史实跑源 8117e7b 对应 GitHub b14e39d。之后只增加实跑的 ranking.cjs、variants.cjs，候选与实测前后端目录树完全相同。最终文档提交仅追加交付记录。证据包内 SHA256SUMS 覆盖原始文件，含 77 张 1440×900、35 张 1920×1080 截图和两张图表区域截取。包含合成数据、实际 HTTP 返回、SSE、SQLite 只读导出、报告、收据、触发序号及截图。未打包数据库、登录配置、会话、凭证和 Chromium 用户目录。工程大日志保留摘要和散列。

## 使用与复现

1. 在推演配置中选择跨区域调配 V3.0。按对象维护数值、单位和预算，核对目标、规则、图层及指标后校验并确认。可从[完整模板](../../../../backend/app/src/main/resources/templates/dispatch.json)核对输入。旧模板不变。新能力见 [API](../../../API.md) 和 [架构](../../../ARCHITECTURE.md)。
2. 创建暂停运行。连续三次计算单步到 T2，查询候选。选中停机状态变更事件，从同一事件分别创建不干预和有限干预分支。在干预支选择资源，人工提交预留。以实际阶段收据核对费用，推进到共同评价点。选择方案比较，指定对照和第一干预方案，另选其余实际分支，评价后切换排名指标。历史光标只读。比较区纵向滚动可看全图和详情。
3. 本轮父运行 b4ed22c8-0d40-4159-ab7e-b167aa9ebc58，切点 #36 T2 v3。每支实际记录在 dispatch/case0～4.json，原始推流回读 stream-0～4.txt，SQLite 对照 sqlite-0～4.json。主成功链收据依次为 #8、#30、#46、#61、#77、#92，世界变更紧随各收据。最终三支均为 #106 v9。启用和恢复同刻、不同事件。业务报告仍保留故障与原始位置。

| 分支 | 到达、恢复 | 停机分钟 | 运输、安装、使用 CNY | 停机损失 | 合计 | 资格 |
|---|---|---:|---|---:|---:|---|
| 对照 | 未恢复 | 600 | 0、0、0 | 10000 | 10000 | 持续，排除 |
| D1 | 预留拒绝 | 600 | 0、0、0 | 10000 | 10000 | 受限，排除 |
| D2 | T92、T122 | 120 | 1500、1000、6500 | 2000 | 11000 | 最快 |
| D3 | T182、T242 | 240 | 2000、1000、2000 | 4000 | 9000 | 综合最低 |
| D4 | T422、T482 | 480 | 2500、1000、500 | 8000 | 12000 | 调配费最低 |

## RD 开发验证

以下均为本候选产品树的开发检查。文件路径相对于证据包，JUnit 方法属于 DispatchTest。金额为模拟 CNY。未恢复的 10000 只覆盖窗口内已观测停机。

| 号 | 实测与定位 |
|---|---|
| 01 | V2 原行为、V3 默认地图、冻结复制隔离、无效引用和负值。v2、variants/variants.json、validation。 |
| 02 | 实际查询四条候选关系，改名 West、逆序、禁用一边、收窄查询授权后减少。dispatch/options.json、variants/variants.json。 |
| 03 | 五个实际分支、三条恢复链见上表。原 A/B 仍 DOWN，E 为 UP。dispatch/case2～4.json。 |
| 04 | D1 收据使用 80 和 100。手工授权不含越级 ENABLE。改成 100 后 T47 到达、T62 恢复，费用 1000。limits/edge-D1.json。 |
| 05 | rejected 六组，含占用、不可用、缺值、单位、禁边与兼容。另在发运后改变兼容性，到达重验拒绝，仅已发生运费。limits/service-D2.json。 |
| 06 | times 单改运输 107 分钟，停机 137、总计 11283.33。单改安装 40 分钟，停机 130。延迟恢复一刻而超限亦排除。 |
| 07 | dispatch/transport.json 及 restart-*.json。发运后同库重启、同键重试、异键重复请求、途中分支，费用 2000→3000→5000。子支推进前仍 T2。 |
| 08 | SQLite 收据 ID、HTTP 事件与阶段状态交叉复算。D2 依次 0、1500、1500、2500、9000、9000，见 sequenceTickActualCny。计划与无等待预测单列。 |
| 09 | 实际 T602、三支金额、两支持续状态见上表。空队列跳时，无逐分钟模型调用。 |
| 10 | limits/free、urgent、limited、empty 的 JSON 分别得到 D4、D2、D3、空集。超预算、超时的实际预留拒绝。 |
| 11 | invalid、validation、times。非法除法、错单位、循环引用、未知及数量超限拒绝。121 分钟每小时 1 元得到 2.02。limits/tie.json 中 D3 和 D4 均为 6000，并列第一。 |
| 12 | scheme-comparability、executionAndRecoveryAreSeparate、limits/late-D2.json。已启用但未恢复仍停机，实际恢复超限不排名。原有 faulty 与同切点限制保留。 |
| 13 | dispatch/live*、history*、reserve*。地图选中后连续切换三画布，核对事件列表一致和历史无可用提交按钮。 |
| 14 | variants/transport-pair.png 在 T2 比较发运中两支，dispatch/plots-map.png 与 plots-flow.png 比较 T602。相同输入使用同一比例、图例、缩放。 |
| 15 | variants/variants.json 实改经度，拒绝外链、脚本字段、未知坐标及悬空线。Geography.test.ts、旧图、临时映射和隔离包回退。 |
| 16 | held、displayed、late、logs/geo5.log 与 geo6.log。真实审批导入，历史 #54 v3 已显示及拦截迟到响应两种次序，撤权后 5→4 个对象，3/1→2/0，派生值 1562→20。双向比较受限，兄弟支保持 1562。 |
| 17 | [印务草稿](../../../../backend/bootstart/src/test/resources/print.json) 使用 ORDER、PLATE、PRESS、PLANT，按订单纸张及页数接单。正常包及删除两模板的临时包均由 UI 导入，T25 校版、T40 开印，75+25+50+60=210。规格反例拒绝。isolated/press.json、printOrder。 |
| 18 | dispatch/rank-*.png、total.json、cost.json、downtime.json 及各支 report。用户明确选择三支，按指标切换。未恢复对照不获胜。 |

## 通用性与风险

GEN-01～05 由变更审查、West 变体、动态印务本体、声明式校验与真实时序验证。GEN-06～08 由查询授权变体、实际试算、指标输入及报告对账验证。GEN-09～10 由移除设备模板后的独立印务运行验证。GEN-11～15 由真实切换、历史回放、比较、地图点击、撤权与迟到响应验证。资源和任务按一对一引用绑定，操作员逐支确认。查询走确定性授权图和声明式执行器，未验证真实 LLM。无搜索实验、真实地图服务或物流报价。

- 首版支持单流程、整数元费用、固定小时费率和精确十进制输出。派生式仅支持 ADD、SUB、HOURLY，未分组、引用在前。未实现任意除法、异币换算或多流程积分。无可比数据时不推荐。
- 地图为本地 WGS84 经纬网 grid-v1，无道路或行政边界。位置信息为模板示例，模拟曲线只表示关联。任务槽位保留在关联图，地图显示未定位数。渲染源摘要 9749d2d43cd25c3e3cdc5112b491e6cd9be57bfc54dd3ccbae135e278644c4e8。双图使用相同冻结布局、默认固定地点及共享缩放。历史回放在单运行工作台，双图比较读取两支实际当前快照，可在同一模拟时刻暂停比对，未新增双历史游标或自由时间插值。
- 原静态模板没有外部扩展源。动态授权检查用已有授权导入流程和本地协议夹具，另加位置、费用及派生指标。在本轮开发中修复了首次与重读的字段集合顺序差异、地图高度裁切和印务导入的版本缺项。未改变原断言。
- 开发调试中出现测试导入、条件数量、初始权限、同名元素、旧服务端口及字段顺序失败，均定位修正。stream1 的临时加载路径错误退出 1，改正路径后 stream2 退出 0，五支 SSE 序号与 HTTP 事件全量一致。构建仍有分块大小提示。本轮历史取消用例有本地 BrokenPipe，断言及总命令正常退出。

## 复跑及独立交接

使用 JDK 21、Maven、Node 24、锁定 pnpm 11.25、Chromium 与 playwright-core。按 execution.json 执行，临时脚本名为本次工作区入口。启动 bootstart 可执行包和 Vite preview，隔离空 SQLite，浏览器从 frontend 运行，设置本地管理员环境变量 STUDIO_ADMIN_PASSWORD、GASS_STAGE6_BROWSER、NODE_PATH 与 OUTPUT。临时包装器只设置本地环境和输出再载入下列仓库夹具。不得在日志写入凭证。

- [browser.cjs](../../../../review-fixtures/scenario-02/browser.cjs) 生成五支。保留同库和同输出再运行 ranking.cjs，另执行 variants.cjs、print.cjs。restart.cjs 在新目录运行一次，停服再起同库，保留该目录运行第二次。移除模板只操作一次性测试包。stream.cjs、changes.cjs 在证据包，分别读取五支推流和执行独立决策变体。
- revocation.py 复用专项 01 启动逻辑并扩展合成本地响应。geo5 保留迟到返回，geo6 在同样操作前先等待指标显示。6.1C 的 session.py 以实际接口驱动已有预览夹具。7A、7D 在生成 inputs.json 后通知 stop-preview。历史原样命令使用本轮实测源 SHA。专项 01 第三轮归档 variants 中 EXT 与两组冷链使用新库，仅适配启动目录、本地登录与端口。见[累计执行映射](regression-results.json)。
- 另一 Work 应检出完整候选 SHA，独立对照冻结清单、批准原件和历史影响映射，使用自己的数据库、变体及输出复跑，重点复核实际收费、预算边界、双支证据、动态撤权、同版本缓存和业务交互。开发自测不得替代独立结论或负责人签认。原阶段六自动门禁记录 BLOCKED/2/false 与修订机制的通过记录分别保留。
