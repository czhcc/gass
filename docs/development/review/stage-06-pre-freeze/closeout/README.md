# 第六阶段开工阻塞专项证据归档

本目录保留三轮专项独立验证中用于核对缺陷、重放主要对照和追溯最终可信版本的原始资产。已逐份校验独立索引的 773、1,173 和 1,690 条记录，共 3,636 份。归档索引记录每个副本的原路径、原 SHA-256、归档路径和归档 SHA-256，原件与副本逐字节一致。三轮原始报告和证据索引保留在原位置。 [归档索引](index.json) · [第一轮](../../../acceptance/stage-06/pre-freeze-resolution-review/review.md) · [第二轮](../../../acceptance/stage-06/pre-freeze-resolution-review-02/review.md) · [第三轮](../../../acceptance/stage-06/pre-freeze-resolution-review-03/review.md)

| 证据 | 入口 |
| --- | --- |
| 首轮 REST 与 SSE 缺陷，以及第二轮连接断开和重连游标反例 | [首轮原始结果](round-01/independent-control-results.json) · [第二轮原样重放](round-02/browser-controls-repeat.json) · [第三轮原样复验](round-03/independent-rerun-results.json) |
| 标准真实 GASS 正例及同库恢复 | [完整 CLI](round-03/product-live/cli-positive.json) · [独立运行摘要](round-03/independent-runtime-summary.json) |
| 获准的较早游标重放及错误请求头 | [完整正例 CLI](round-03/actual-replay-final/cli-positive.json) · [完整反例 CLI](round-03/actual-replay-final/cli-replay-unexpected-header.json) · [实际游标及到达观测](round-03/physical-approved-replay.json) |
| 同一取点 REST、时钟与历史只读 | [时钟与 REST 实测](round-03/clock-live/clock-proof.json) · [历史窗口负例](round-03/product-write/cli-history-write-rejected.json) · [只读对照](round-03/browser-controls.json) |
| SSE 客户端、CDP 与转发观测及七项专项反例 | [标准浏览器采集](round-03/product-live/stage6-browser/capture.json) · [较早游标采集](round-03/actual-replay-final/stage6-browser/capture.json) · [补充 CLI 调用结果](round-03/supplemented-cli-results.json) |
| 基础设施、两层契约和阶段 1～5 累计回归 | [输入及覆盖核验](round-03/input-audit.json) · [历史门禁](round-03/historical-replays.json) · [历史 Java 实测](round-03/historical-java-results.json) |
| 合并后集成复跑 | [命令和实际结果](integration-results.json) · [真实产品 CLI](integration-product-cli.json) |

完整 CLI 案例保留实际输出、索引覆盖的隔离输入、关键原始观测和 Reviewer 夹具。样例内的业务契约、清单、批准和候选仅用于隔离验证。要重跑浏览器或双 JVM 场景，需从指定 Git 版本重新构建，并用归档夹具生成新认证会话、浏览器配置和 SQLite 数据库。归档不包含密码、Cookie、Token、浏览器配置目录或运行数据库。真实运行记录里的本地路径仅用于追溯。

证据归档以登记的候选为准。门禁新版本、两份指南及 18 个受保护文件的原始 Git blob SHA-256 见可信登记。 [可信基础设施登记](../../../acceptance/stage-06/trusted-infrastructure.json) · [专项总结](../../../acceptance/stage-06/pre-freeze-resolution-summary.md)
