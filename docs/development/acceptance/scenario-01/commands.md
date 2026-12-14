# 候选 1fc773b82eb5c56de1bee20663f442bc41ccd779 命令与退出码

使用 JDK 21、Maven 3.9.11、pnpm 11.25.0、Chromium 158、playwright-core 1.66.0。依赖缓存来自基线准备。MOCKITO 为本地已有 mockito-core JAR 绝对路径。历史脚本按项目约定设置 GASS_STAGE6_JAVA、GASS_REVIEW_JDEPS、GASS_STAGE6_BROWSER、GASS_STAGE6_MAVEN、前端 dist 路径及 Maven settings 和 javaagent 参数。未提交本地代理配置、凭证、浏览器会话及数据库。

| 目录 | 命令 | 退出码 | 观察 |
| --- | --- | ---: | --- |
| backend | `mvn -o -B -ntp -DargLine=-javaagent:$MOCKITO verify` | 0 | 246，失败、错误、跳过均为零，含 8 个新增用例 |
| backend | `mvn -o -B -ntp spotless:check` | 0 | 格式检查通过 |
| 根 | `python -B docs/development/acceptance/stage-06/resolution-evidence/architecture.py` | 0 | common、app、bootstart 单向依赖 |
| frontend | `pnpm install --offline --frozen-lockfile` | 0 | 锁定依赖 |
| frontend | `pnpm test` | 0 | 28 文件，134 项通过 |
| frontend | `pnpm build` | 0 | vue-tsc 和 Vite 成功，有大分块提示 |
| 根 | `STAGE6_SOURCE_SHA=$(git rev-parse HEAD) python -B review-fixtures/stage-06/run-historical-proof.py --output /tmp/hist6` | 0 | 110 原样、4 补充、36/36 类型化。延迟取消夹具有断连日志，未跳过断言 |
| 根 | `GASS_7A_REPLACEMENT_RUN=scenario67a python -B docs/development/acceptance/stage-07/7a/fixtures/replacement-discovery.py` | 0 | 本地反例，生成 inputs 后以 stop-preview 正常结束 |
| 根 | `GASS_7B_COMPARABILITY_RUN=scene06 python -B docs/development/acceptance/stage-07/7b/fixtures/scheme-comparability.py` | 0 | 实际导入和可比性 |
| 根 | `GASS_7D_REPORT_RUN=scenario67d python -B docs/development/acceptance/stage-07/7d/final-expression/fixtures/preview.py` | 0 | 四景报告、重启、评价边界。写出 inputs 后 stop-preview |
| 根 | `GASS_7D_AUTH_RUN=scene06 python -B docs/development/acceptance/stage-07/7d/fixtures/report-authorization.py` | 0 | 历史报告权限 |
| 根 | `GASS_7B_COMPARABILITY_RUN=late8 python -B review-fixtures/scenario-01/revocation.py` | 0 | 真实服务与 Chromium，旧响应挂起、同页撤权、兄弟支复核 |
| frontend | `node /tmp/browser/run6.cjs` | 0 | 调用 browser.cjs，创建、分支、比较、变体及跨域配置 |
| frontend | `node /tmp/browser/removed.cjs` | 0 | 设置 WITHOUT_TEMPLATE=1 后调用 browser.cjs |
| frontend | `node /tmp/browser/invalid.cjs` | 0 | 调用 invalid.cjs，验证未创建运行 |
| frontend | `node /tmp/browser/report.cjs` | 0 | 调用 report.cjs，取前一轮业务报告定位证据 |
| frontend | `node /tmp/browser/graph.cjs` | 0 | 调用 graph.cjs，从关联图点击 D 后提交 |

## 复跑方式

浏览器命令中的临时启动文件只负责设置环境变量及 require 仓库同名脚本，run6、removed 均使用 browser.cjs。设置 OUTPUT 为独立空目录、STUDIO_ADMIN_PASSWORD 为隔离服务的测试登录口令、GASS_STAGE6_BROWSER 为 Chromium 路径、NODE_PATH 指向安装了 playwright-core 的 node_modules。复现脚本从交付提交取得，产品检出上述候选。使用全新隔离库启动服务，前端运行生产预览，命令分别为

```sh
java -jar /tmp/server6.jar --server.address=127.0.0.1 --spring.datasource.url=jdbc:sqlite:/tmp/ui6.db
# frontend 目录
node node_modules/vite/bin/vite.js preview --host 127.0.0.1 --port 5173
node ../review-fixtures/scenario-01/browser.cjs
node ../review-fixtures/scenario-01/invalid.cjs
node ../review-fixtures/scenario-01/report.cjs
node ../review-fixtures/scenario-01/graph.cjs
```

server6.jar 是 verify 的可执行 JAR 副本。以上两个常驻进程按可访问性和真实业务结果判断，不统计为测试退出码。图谱点击脚本依赖 1920×1080 中文布局，提交前检查实际高亮 ID。移除模板测试使用另一份隔离 JAR 解出 BOOT-INF/lib/app-*.jar，用 zip -d 删除 continuity.json、zip -0 写回，单独新库启动，再执行 `WITHOUT_TEMPLATE=1 node ../review-fixtures/scenario-01/browser.cjs`。阶段七历史脚本沿用 java.exe 文件名，在 Linux 测试 JDK 中使用指向同一 java 的符号链接。确定性本地协议未连接真实外部服务。

## 过程中失败及处置

- 新画布范围用例先失败，增加范围配置后全量通过。首次前端全量退出 1，旧导航精确枚举缺新入口，保留所有旧入口断言后复测。
- 初轮 Maven verify 退出 1，暂停后步数从 0 变为 1。普通轮次准备前复核已取消租约，保留原断言，后续全量通过。
- 浏览器初轮试算错误依赖故障状态，模板调整后初态 120 可试算。旧构建未包含新解析路由，最终使用校验成功的 JAR。
- 履约 JSON 经 HTTP 导入时遇到缺省原始类型字段，脚本退出 1。用完整传输结构重测成功。改名变体初测在尚处 T2 时断言恢复，脚本退出 1，改为按真实时钟推进到 T3 并保留结果断言。
- 基线历史分段补测见 baseline-supplement.md。本候选历史整轮直接退出 0。
