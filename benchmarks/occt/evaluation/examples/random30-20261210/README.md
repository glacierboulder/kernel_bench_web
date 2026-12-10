# OCCT 30 题增强样例集

原始题单共 30 题。30 题均有通过独立 B/F 重放和标准套件的样例，共 231 条（DRAW 188 条，C++ 43 条）。
B 侧 217 条几何断言失败，14 条命中题目合同认可的 CPU 上限。F 侧全部通过。

首轮通过 16 题，有限重试新增 1 题，13 题重跑新增 11 题，共用 BRep 输入修复再新增 2 题。
去重审计保留 226 条待比较、5 条同候选输入待审断言。这些数字按已验证候选计，尚无逐条确认独立计分的结论。

新版程序从这批回执分出 226 个候选执行组。225 条在本题候选中没有找到相同执行，另外 6 条属于同组。带子进程或任意 Tcl 块的样例按完整执行身份比较，避免把相同外层日志误当成相同操作。原题缺少可比较证据时，仍保留待比较。

## 使用

从 [索引](index.json) 按题目查归档、SHA-256、锁定构建身份和候选状态。归档包含可解包的标准套件、原始测试材料及独立重放和去重回执。
用 `tar -xJf bundles/题目ID.tar.xz -C 回放目录` 解包。入口位于 `cases/题目ID/standard-suite/suite.json`。
复跑需提供索引对应的 B/F 构建及源码。按 [Benchmark Augmenter 使用指南](../../../../../scripts/experiments/benchmark_augmenter/README.md) 的标准套件验证方式准备两侧构建回执和 `source-job` 目录。

## 逐题结果

| 题目 | 已验证样例 | 来源 |
|---|---:|---|
| [occt-29323](bundles/occt-29323.tar.xz) | 10 | 首轮 |
| [occt-23612](bundles/occt-23612.tar.xz) | 6 | 有限重试 |
| [occt-23214](bundles/occt-23214.tar.xz) | 8 | 13 题重跑 |
| [occt-26310](bundles/occt-26310.tar.xz) | 10 | 13 题重跑 |
| [occt-28486](bundles/occt-28486.tar.xz) | 10 | 首轮 |
| [occt-github-1644-offset2d](bundles/occt-github-1644-offset2d.tar.xz) | 2 | 13 题重跑 |
| [occt-25781](bundles/occt-25781.tar.xz) | 1 | 共用输入修复 |
| [occt-github-1644-offset-plane](bundles/occt-github-1644-offset-plane.tar.xz) | 4 | 13 题重跑 |
| [occt-25385](bundles/occt-25385.tar.xz) | 10 | 首轮 |
| [occt-29028](bundles/occt-29028.tar.xz) | 1 | 共用输入修复 |
| [occt-26776](bundles/occt-26776.tar.xz) | 10 | 13 题重跑 |
| [mantis-32502](bundles/mantis-32502.tar.xz) | 8 | 13 题重跑 |
| [mantis-33615](bundles/mantis-33615.tar.xz) | 8 | 首轮 |
| [mantis-31470](bundles/mantis-31470.tar.xz) | 10 | 首轮 |
| [occt-25952-bopcurves](bundles/occt-25952-bopcurves.tar.xz) | 10 | 首轮 |
| [occt-25715](bundles/occt-25715.tar.xz) | 9 | 13 题重跑 |
| [occt-github-1177](bundles/occt-github-1177.tar.xz) | 4 | 13 题重跑 |
| [occt-25890-section](bundles/occt-25890-section.tar.xz) | 6 | 首轮 |
| [occt-24097](bundles/occt-24097.tar.xz) | 10 | 首轮 |
| [mantis-32942](bundles/mantis-32942.tar.xz) | 10 | 首轮 |
| [occt-24313](bundles/occt-24313.tar.xz) | 9 | 首轮 |
| [occt-28366](bundles/occt-28366.tar.xz) | 4 | 13 题重跑 |
| [occt-29496](bundles/occt-29496.tar.xz) | 10 | 首轮 |
| [occt-24161](bundles/occt-24161.tar.xz) | 8 | 首轮 |
| [occt-27780](bundles/occt-27780.tar.xz) | 10 | 首轮 |
| [occt-544](bundles/occt-544.tar.xz) | 8 | 13 题重跑 |
| [occt-github-1587](bundles/occt-github-1587.tar.xz) | 6 | 首轮 |
| [mantis-33244](bundles/mantis-33244.tar.xz) | 10 | 首轮 |
| [occt-30760](bundles/occt-30760.tar.xz) | 9 | 13 题重跑 |
| [occt-24905](bundles/occt-24905.tar.xz) | 10 | 首轮 |
