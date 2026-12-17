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

## 已归档待复核的 7 题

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
