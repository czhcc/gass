# 场景专项 01 独立验收后的开发修复与复跑记录

2026-12-14，分支 `feat/scenario-driven-workbench`。保留首版开发报告及历史正式验收记录。前两轮独立验收均为 FAILED。以下记录开发方工作，独立结论请查对应验收报告。

## 交付对象

- 开发基线 `02ef7a901acd876e41ec67010b878b8bdd80aa02`。沿用 [开工批准](owner-approval.json) 和 [清单](check-manifest.json)，SHA-256 为 `9b26cf3964fcd19c43e7e01996a242e29a84e19fb332df836d284ec979694a90`。批准范围未扩展。
- 首轮原始候选 `1fc773b82eb5c56de1bee20663f442bc41ccd779`，74 项中 55 项通过、19 项失败。第二轮原始候选 `d882286c2036336b5e4642c3ba53a77f95ee101d`，关闭 001、003、004、007、008、009，002、005、006 仍失败，另发现 010。
- 第三轮原始候选 `c0274e8d4591f8e61bf37a6657053d9fbec444c0`，对应 GitHub 提交 `45a6113adc84e3f55cc636725a05232a91424b7e`。两者文件树均为 `b6384dc8d62880a359f9eda1008fd6bfa9345b4a`。通过 GitHub 接口逐个创建提交会改变提交者元数据，提交消息内保留原始提交对象及 SHA，独立复验从 Git 增量包检出原始候选。可用 git rev-parse HEAD^{tree} 核对检出的版本。
- [初版实现说明](development-report.md) 与 [初版执行记录](commands.md) 按原候选保留，本轮有变化的部分以本记录为准。

## 逐项修复

| 缺陷 | 原因与改动 | 回归重点 |
|---|---|---|
| 001 | 删除测试与维护测试共用内存库，按类隔离测试上下文，保留旧断言 | 逆序全量验证 |
| 002 | 直接读取快照、比较差异和部分元数据绕过了授权刷新。按分支当前可见范围投影状态、回放、操作、布局及比较结果，限制复制，撤权事件对外仅发通知和坐标。工作台取消过期请求，动态运行可临时绑定可见对象 | 同版本撤权、无权分支与导入前分支比较、兄弟支、迟到响应、原审计记录 |
| 003、004 | 预览遮挡关系编辑，替换时可能覆盖改动。调整区域并在替换有改动的草稿前确认 | 两种视口、取消与确认覆盖 |
| 005 | 扩展通用草稿、类型、关系、参数、规则、角色、指标和布局表单。预检依据约束消息跳回相应步骤。确认页列出相对载入草稿的定义变化，事务成功后由工作台显示真实修订 ID | 容量负值、说明和参数编辑、预检、复制运行 |
| 006、007 | 禁止重叠及未知布局字段，前端从实际矩形边界起绘连线 | 172×96 临界间距分别测试横纵两轴。额外 SVG 字段不进入冻结配置 |
| 008 | 区分授权对象集合和指标所属类型，避免将其他类型误计为缺失 | 多类型跨域评价，仍校验全部选定对象权限 |
| 009 | 用已配置且经校验的契约补充匹配的方案比较建议，注明来源，冲突时点不自动套用 | 方案原句、模板、含糊问题，保留用户确认 |
| 010 | 接收请求后才创建演示世界，初始化和预检可能互相占用世界锁及唯一数据库连接。改在所有单例初始化完毕、服务监听前补全演示世界 | 新库启动、重复初始化及预检无运行残留 |

## 复跑说明

命令沿用初版环境变量和锁定依赖，使用本地模型与本地测试数据。测试环境并行压力较大时，开发方出现两次 Chromium 进程崩溃和一次历史夹具中断（均退出 1）。以下列出复跑结果。早期前端撤权测试曾出现版本号短暂消失，保留原测试并修复后重跑。

| 目录 | 命令或入口 | 退出码 | 观测 |
|---|---|---|---|
| backend | `mvn -o -B -ntp -DargLine=-javaagent:$MOCKITO -Dsurefire.runOrder=reversealphabetical verify` | 0 | 252 项，失败、错误和跳过均为 0 |
| backend | `mvn -o -B -ntp spotless:check` | 0 | 通过 |
| 根 | `python -B docs/development/acceptance/stage-06/resolution-evidence/architecture.py` | 0 | 依赖方向符合约束 |
| frontend | `pnpm install --offline --frozen-lockfile` | 0 | 修复期间已锁定安装，此后依赖未变 |
| frontend | `pnpm test --maxWorkers=2 --minWorkers=1` | 0 | 30 文件，147 项通过 |
| frontend | `pnpm build` | 0 | 类型与构建通过，有大分块提示 |
| 根 | `STAGE6_SOURCE_SHA=$(git rev-parse HEAD) python -B review-fixtures/stage-06/run-historical-proof.py --output "$PWD/../devhist3"` | 0 | 原样 110、补充 4、类型化 36/36。取消用例有本地测试服务 BrokenPipe 日志 |
| 根 | `GASS_7B_COMPARABILITY_RUN=lateR3 OUTPUT="$PWD/../devproof3" NODE_PATH=/tmp/browser/node_modules python -B review-fixtures/scenario-01/revocation.py` | 0 | 动态撤权、同坐标与迟到响应 |
| frontend | `node /tmp/browser/run9.cjs`、`node /tmp/browser/report9.cjs`、`node /tmp/browser/invalid9.cjs`、`node /tmp/browser/graph9.cjs` | 各 0 | 分别载入 review-fixtures/scenario-01 下 browser、report、invalid、graph 四个同扩展名脚本。运行前设置 OUTPUT、STUDIO_ADMIN_PASSWORD、GASS_STAGE6_BROWSER、NODE_PATH。服务为独立 SQLite 的 bootstart jar 与 Vite preview，端口 8080 与 5173。报告读取前一脚本输出，服务重启后继续使用同库 |
| 根 | `GASS_7B_COMPARABILITY_RUN=compareF3 python -B docs/development/acceptance/stage-07/7b/fixtures/scheme-comparability.py` | 0 | 数据与权限可比性 |
| 根 | `GASS_7D_AUTH_RUN=authF3 python -B docs/development/acceptance/stage-07/7d/fixtures/report-authorization.py` | 0 | 历史报告权限 |
| 根 | `GASS_7D_REPORT_RUN=scenarioF37d python -B docs/development/acceptance/stage-07/7d/final-expression/fixtures/preview.py` | 0 | 四景报告、重启，生成 inputs 后按夹具约定写入 stop-preview |
| 根 | `GASS_7A_REPLACEMENT_RUN=scenarioF37a python -B docs/development/acceptance/stage-07/7a/fixtures/replacement-discovery.py` | 0 | 候选发现，生成 inputs 后按夹具约定写入 stop-preview |
| frontend | `WITHOUT_TEMPLATE=1 node /tmp/browser/run9.cjs` | 0 | rem9.cjs 包装器，复制可执行包并只移除内嵌 app 包中的 continuity.json。模板请求 409，旧场景 200，导入履约草稿并运行至 READY、PAID、HELD |
## 业务结果

开发自测包的可执行 jar SHA-256 为 `8f9c1446fb08ff262a10df90a73e64ce2344a80ea481592f59bf525da5bafb6c`。同一父运行 `8604059f-dd3c-4e48-8453-1607fbeb07f7` 创建两支。报告与评价逐项对账，运行数和剩余故障数按评价时点，停机为累计对象刻。

| 场景 | 运行 ID | 坐标 | 运行流程数 | 停机 | 剩余故障 |
|---|---|---|---:|---:|---:|
| 对照 | 974263aa-c876-4e1c-b36f-b1ac3daaea15 | T3/v3 #15 | 0 | 1 | 2 |
| 人工启用 | c331ed90-152e-40bd-8183-dd9ff10ec05e | T3/v5 #37 | 1 | 1 | 2 |
| 容量不足 | d7a115e2-82b7-40e8-9fb9-7d9234a5ba5e | T3/v3 #61 | 0 | 1 | 2 |
| 延迟两刻 | b27984f7-8494-4611-b2fa-6156eed40aaf | T4/v5 #80 | 1 | 2 | 2 |

- 容量不足回执为“可用容量 80，低于流程要求 100”，输入输出版本均为 3。关联图提交启用后 C 仍停机，规则在 T3 将其恢复，E 始终正常。换名、换序、改配色及标签后通过同一路径。履约场景使用另一套类型与编码，并检查单画布限制。独立验收另建冷链场景。
- 运行中临时映射撤权前后显示 5 → 4 个节点，评价可计对象与待机数从 3/1 变为 2/0，兄弟支仍为 3/1。切换画布与证据定位期间未推进事件。开发方 36 张截图中，1440×900 有 17 张，1920×1080 有 19 张。
- 变更文件见 [候选文件清单](repair-files.txt)。按基线到第三轮候选的 Git 差异生成。

## 限制和准入边界

- 表单提供常用编辑操作。复杂表达式及部分高级程序结构仍需高级编辑，删除对象后的表达式引用需要核对。试算与正式创建分离，实际修订 ID 在创建事务完成后可见。自然语言建议仅限可识别表达与匹配的已配置契约。生产构建存在大分块警告。
- 新配置使用本地模拟模型，不开启外部知识扩展。实际撤权在原可扩展运行的临时 SVG 映射中复验，未接入真实外部服务。复验方另经数据库注入了正常配置接口会拒绝的未来对象绑定。在未导入该对象且从未撤权的分支，布局元数据可留有该标识。此类越过校验的数据写入不受支持。
- 独立验收结论和负责人正式准入分开记录。未改写历史验收结论，未增加自动门禁，未发布 main。

## 独立复验交接

第三轮独立复验报告结论为 **PASSED**，覆盖第二轮遗留三项和新增启动问题，累计 10 项缺陷在正式操作路径均已关闭。未将前两轮失败报告改为通过。独立会话使用干净检出目录另行启动服务和采集证据。最小间距连线的可点击区域较小，预检按错误关键词定位编辑步骤，不能保证自动聚焦具体字段。负责人视觉、交互及报告签认待完成。

下列摘要用于核对私有交付件。原始证据不进入公开仓库。

| 文件 | SHA-256 |
|---|---|
| GASS_场景驱动专项01_独立验收缺陷清单.md | 608f9d4009ade617d94f7b595dd9aecdbce3e0599541e91f0e41a5842b48ff58 |
| GASS_场景驱动专项01_界面与原型对照评审.md | c3eed1a10c80141f568e8d41b7965869a37c02c4293fe794c520afef07fb2cc8 |
| GASS_场景驱动专项01_第一次独立验收报告.md | 3f1e52856d7926e6131c985ef32e03d60cc857d4e333037f2e9cbed6f2305f2e |
| GASS_场景驱动专项01_第一次独立验收证据.zip | 83ca89041993ca978145b03df3f17610a6a5fd7c4cc0a3e6bb675fc380282e25 |
| GASS_场景驱动专项01_逐项验收结果.xlsx | 3cfbae88e2384a4eb926dfef4953910123893cb14a0c2605866a2f1f33198b0b |
| GASS_场景驱动专项01_第二次独立复验报告.md | 26cf81949eb01f22966141154bf7b97ec6ba2ca814b217680e5c9b5908497f40 |
| GASS_场景驱动专项01_第二次独立复验证据.zip | d36d81fe7d279358ea6a17a8e68cc9c5786fcdb027707d3274e6a375efcd855b |
| GASS_场景驱动专项01_第三次独立复验报告.md | e0fb5492debd114bcebbf3a9cfe7019f724b74a1d28d7b812b208f2ac2703f8e |
| GASS_场景驱动专项01_第三次独立复验证据.zip | 40545134add3ac476741c0a3d81e581dda0cd19078a07012a890b16bd0da8586 |
| GASS_第三轮开发自测截图与业务记录.zip | f45bfecaa2e83e375dfb7a3ec30efd01fac65db6ef37bde8ab1d3a6b16d7524b |
| GASS_第三轮实测界面与业务结果.html | 63da6af006b6e46060c8cb001208064ea431c5c99626b54ce91e3032f6199292 |
