# 选题与复核任务

从仓库根目录生成最新清单。每行 ID 可直接交给 [`prepare --issues-file`](augmentation.md)。按最新分支的清单和团队的认领记录分工。此命令只读题库，不会给题目上锁。

```bash
mkdir -p data/tasks
python3 -m augmenter backlog --status augmentation --format ids > data/tasks/unassigned.txt
python3 -m augmenter backlog --status augmentation --runner draw_case_v1
python3 -m augmenter backlog --status augmentation --runner cpp_case_v1
python3 -m augmenter backlog --status validation
python3 -m augmenter backlog --clue any --format json
```

## 2026-12-17 的起点

| 状态 | 题数 | 工作 |
| --- | ---: | --- |
| `augmentation` | 43 | 没有增强记录。31 题使用 DRAW，12 题使用 C++。检查本地源码后再分配批次。 |
| `validation` | 7 | 已有候选归档，暂无准入。先复核证据和判据。 |
| `admitted` | 60 | 已有早期登记或至少 1 个获准入候选。单个候选仍可能需要复查。 |

状态来自 [singles.lock.json](../benchmarks/occt/singles.lock.json) 和 [augmentations.json](../benchmarks/occt/evaluation/augmentations.json)。运行器取自各题的 original 检查点。`--clue` 按问题线索筛选，可和状态组合。数据集完整性由 `python3 -m backend.dataset` 检查。

## 未增强的 43 题

这次用已补齐相关源码对象的本地仓库和仓库内派生材料预检，37 题能准备 B/F，可选 30 题和 7 题候补。预检不含实际编译。

其中 10 题需要额外确认参考修复。包括 `mantis-29972`、`mantis-30703`、`mantis-31404`、`mantis-32721` 和 `occt-github-` 开头的 1163、1371、1501、1550、1601、1702。认领时留出复核时间。以当前 `preflight.json` 中的 `qualification_required` 为准。运行 `build` 会在编译后自动用原题做双侧验证，按各题断言或失败签名判断参考是否合格，失败时保留 `reference-qualification.json`。

还有 6 题需要补齐材料。

- `mantis-30082`、`mantis-30202`、`mantis-33541`、`mantis-31602`、`mantis-32850` 涉及两份外部源码包。用 `python3 -m augmenter backlog --clue external_baseline` 查看题号与文件名的对应关系。核对[外部证据清单](../benchmarks/occt/evaluation/provenance/external-evidence-archive.json)，把 `BENCH_SOURCE_BUNDLES` 指向文件所在目录后重做预检。已有可用的完整 B/F 对象时也可通过 `--repository` 提供。
- `occt-github-1738` 尚缺可核验的 F。先查上游修复范围，按[修题指南](issue-repair.md)确认独立的修复版本和原题判据。历史预检结论会随材料补齐而变化。

## 原生复验

2026-12-19 已复验下面七题。当前 110 题中，67 题有正式增强检查点，43 题待增强。全库共 941 个检查点，其中 491 个是已登记的增测。执行页首命令获取最新数量。

七题的 37 个增测各做两种检验。先用同源故障版和参考版重放归档，再以正式冻结评测器跑隐藏检查点和每题回归对照。23 个几何用例均为故障版断言失败、参考版通过。另 14 个性能用例验证操作开始后故障版收到 SIGXCPU，参考版在时限内通过几何断言。7 个回归对照在两侧均通过。

- 保留原归档。增强索引中的 `revalidation` 指向[补验记录](../benchmarks/occt/evaluation/provenance/revalidation/)，逐题绑定两次重放摘要、双侧构建、脚本、输入、判据及正式脚本。运行 `python scripts/integrate_verified.py` 检查归档和正式题库能否一致再现。
- 旧计划保留构造和类型检查，核对两个操作数、布尔前置条件、操作及测量指令。按命名断言检查数量、体积、长度和有效性。
- 性能题 24161、25890-section 使用 52 秒 CPU 和 55 秒墙钟。输入核验后，原题写入 `BENCH_VALIDATED_INPUTS_START_OPERATION`，操作结束写入 `BENCH_OPERATION_DONE`。增测使用两次 B-Rep 验证和 DRAW 操作事件。缺少操作开始证据、操作已完成、启动错误或墙钟超时均不能确认性能回归。正式评测保留原始超时记录。

### 复验前的归档状态

| 题目 | 未准入原因 | 候选数 | 复核重点 |
| --- | --- | ---: | --- |
| occt-24161 | `baseline_cpu_limit` | 8 | 区分 CPU 回归和墙钟超时 |
| occt-25890-section | `baseline_cpu_limit` | 6 | 核对输入、预算和 F 侧几何断言 |
| occt-25781 | `missing_paired_replay` | 1 | 补同一输入和判据下的 B/F 证据 |
| occt-28195 | `missing_paired_replay` | 5 | 同上 |
| occt-29028 | `missing_paired_replay` | 1 | 同上 |
| occt-29843 | `requires_plan_interpreter` | 7 | 核对计划解释后的执行语义和原生适配 |
| occt-30760 | `requires_plan_interpreter` | 9 | 同上 |

另有 `occt-24429` 的一个已准入样例，旧归档 B 为 `geometry_fail`，原生重放 B 为 `runtime_error`，记录中出现 `OSD_SIGSEGV`。用 `--clue native_replay_discrepancy` 获取候选 ID，按[问题复核步骤](issue-repair.md)比较两条执行路径。暂时单列统计。

交接前重新生成清单，标明题号、运行目录外可共享的证据、负责人和仍未解决的问题。参见[交付模板](contributing.md)。
