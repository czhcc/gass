# 第五阶段收尾证据归档

[归档索引](archive-index.json)保存五轮候选 SHA、门禁状态、正式报告摘要、核对的原始证据总数，以及归档相对路径、原始 SHA-256 和归档 SHA-256。[正式验收目录](../../../acceptance/stage-05/)内的原索引使用验收环境绝对路径。清理构建目录后，可用归档索引定位保留的关键文件。

各轮保留原始业务轨迹、证明对照、依赖图及恢复证据。第五轮另保留累计回归的 Java 夹具与助手类。JSON 证据保持原字节。部分合成测试的固定管理员口令改为运行时生成的试验值，变化逐项标记。归档不包含数据库、完整服务器日志或真实业务凭证。

复现时将同轮夹具复制到该候选的隔离副本 `backend/bootstart/src/test/java`，按 `package` 建立目录并删除文件名前缀 `EV-NNN-`。第五轮累计夹具需要独立写入目录 `REVIEWER_STAGE5_OUTPUT` 和 `REVIEWER_REPAIR_OUTPUT`。将同一个随机测试值设置给 `REVIEWER_FIXTURE_PASSWORD` 和 `STUDIO_ADMIN_PASSWORD`。在隔离副本执行 `mvn -pl bootstart -am test -Dspotless.skip=true -Dtest=Reviewer*Test -Dsurefire.failIfNoSpecifiedTests=false`。格式开关用于保留独立夹具原有格式，正式仓库另行执行 Spotless。
