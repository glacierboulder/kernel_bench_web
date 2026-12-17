> 历史记录。旧路径、题单和 kf 补丁不适用于新实验。请从[当前增强教程](../../augmentation.md)开始。

# OCCT 40 题增强流程交接

## 目标与边界

目标是让清单中的单 issue 题进入 Benchmark Augmenter；增强候选经 B/F 验证、独立重放后，能导出并导入 Kernforge。清单是 augmenter-40-issues.txt（当时的清单），共 30 道 C++ 和 10 道旧 DRAW。C++ 保持原生 C++ 检查，DRAW 保持 Tcl；不做批量语言转换。无法证明参考版本或判据的题列为排除项，最多 9 道，并在 `preflight.json` 留下原因。

`occt-github-1738` 当前没有已登记且可重建的 F 版本，先排除这 1 道。上游 PR #1754 仍是候选，不作为正式 F。`occt-544` 使用已记录 B/F 补丁和 `expected_baseline_signals: [24]`：它只判定原脚本是否按记录的信号失败、修复版是否到达 `TEST_DONE`，不声称几何通过。B 在配对回放中约 57.1 秒后收到 SIGXCPU，因此 suite 使用 60 秒单题限时和 75 秒 checkpoint 限时；更短的限时会把预期信号误判成超时。

本服务器只做兼容抽样验收，不启动 40 题的真实增强批次，因此不会重跑此前已有实验的 6 道题。第二台服务器启动批次前，按那 6 题的既有实验回执确认 ID，并保存 `completed-issues.txt` 与回执索引；从 40 题清单复制出 `remaining-issues.txt`，只移除这 6 个已完成 ID，再用它预检和运行，避免修改已冻结的 `preflight.json`。本仓库没有把这 6 个 ID 的来源回执冻结在本分支里，不能按猜测排除或重复计数。

## 兼容方式

- C++ 原题走 `cpp_case_v1`。Kernforge 导出器打包 `.cpp/.cxx`、头文件闭包、输入文件、目标库和退出结果；C++ probe 编译并运行原入口，保留每题自己的几何判据。
- 旧 DRAW 原题走 `draw_case_v1`。现有 Tcl 脚本保留，通过命名断言和完成记录验证；没有几何断言的题不能把 `TEST_DONE` 当作几何通过。
- Kernforge 的 DRAW 导入器按 OCCT 版本解析 `src/DrawResources` 或 `resources/DrawResources`，不假设资源目录只有一种布局。
- 构建挂载路径固定在 `/workspace/build` 时，WOK 主机编译器使用同一挂载路径，避免生成头文件仍留在沙箱里。构建串行，每个编译任务 1 线程；增强 agent 并发上限为 4。
- Kernforge 兼容补丁在 [benchmark-augmenter-kernforge-compat.patch](benchmark-augmenter-kernforge-compat.patch)，基于 Kernforge commit `83b64646d566d434a767421e18f78b8376e9479f`。在该版本上已用 `git apply --check` 验证。应用前先确认目标服务器的 Kernforge 基线；基线不同则先检查补丁，不能盲目强制应用。

## 预检及运行命令

先在另一台服务器取得本项目分支和 Kernforge。使用已有 Conda 环境；不要把 API key 写入命令或日志。

```bash
cd /path/to/OCCT_kernel_bench_web
git switch dev/benchmark-augmenter-full-20261206
cd /path/to/kernforge
git rev-parse HEAD  # 应为 83b64646d566d434a767421e18f78b8376e9479f，或人工核对过的兼容基线
git apply --check /path/to/OCCT_kernel_bench_web/docs/benchmark-augmenter-kernforge-compat.patch
git apply /path/to/OCCT_kernel_bench_web/docs/benchmark-augmenter-kernforge-compat.patch
cd /path/to/OCCT_kernel_bench_web

export KERNFORGE_ROOT=/path/to/kernforge
export RUN="$PWD/data/occt-40-20261208"
# 先从 40 题清单复制一份 remaining-issues.txt，并按真实实验回执删除已完成的 6 个 ID。
conda run --no-capture-output -n consisqa python \
  scripts/experiments/benchmark_augmenter/prepare.py \
  --root "$RUN" --seed 20261208 --count 40 \
  --issues-file /path/to/remaining-issues.txt
```

本服务器对完整 40 题做过预检，结果为 39 道可运行、1 道不兼容。另一台服务器的预检应检查剩余清单的每个 ID；先看 `decisions` 和 `selected`：`selected` 是可运行题，其他题须有明确原因；不兼容数不得超过 9。冻结后直接运行选中题：

```bash
conda run --no-capture-output -n consisqa python \
  scripts/experiments/benchmark_augmenter/freeze_implementation.py "$RUN"
/home/wz/.codex/skills/codex-long-jobs/scripts/codex-long-jobs start \
  --name occt-40-augmenter-20261208 \
  --log "$RUN/batch.log" \
  --success-pattern '^BENCHMARK_AUGMENTER_BATCH_FINISHED$' \
  --delivery auto --viewer none -- \
  conda run --no-capture-output -n consisqa python \
  scripts/experiments/benchmark_augmenter/batch.py "$RUN" --no-pilot
```

后台任务完成后核验 `batch-summary.json`、每题 `summary.json`、`standard-validation.json`、`duplicate-audit.json` 和 `integrated-validation.json`。成功标记本身不代表每题通过。正式接受要求：被保留题能完成 agent 流程；候选在 B 上触发目标失败、在 F 上通过；独立回放一致；导出题库后原题、邻域题和 control 可由 Kernforge suite driver 导入并验证。

## 当前抽样验收证据

- Web 仓库定向测试：40 passed、15 subtests passed；准备脚本测试：3 passed。
- Kernforge C++/DRAW 导出与 probe 测试：Python 27 passed、Node 2 passed；Kernforge 全套测试另有 Python 93 passed、Node 194 passed、13 skipped、0 failed。
- 固定假 agent 的 C++ 23214 和 DRAW 29028 样例各生成 1 个候选；B/F 配对检查与标准 suite 检查 `all_match=true`。这是流程冒烟，不调用真实模型，也不代表两题的增强结论已获几何裁定。
- C++ Kernforge 导入回放中 23214 的 B 为几何失败、F 为几何通过；DRAW 导入样例也有独立 B/F 验证回执。
- GCC 13.4 下 1371 的 B/F 参考都成功编译。该构建只验证 1371 编译，不扩大为 40 题全量构建结论。
- 最终 40 题兼容预检检查了全部 40 个 ID，39 selected / 1 incompatible；唯一不兼容是 `occt-github-1738`，原因是本地没有已登记的 F 补丁或独立 F commit。其余 39 道通过了准备、引用版本解析、原题 runner 和公开材料导出预检。
- 544 经 Kernforge 导出的 `public_original.py` 实际抽查：F 返回 0，状态为 `execution_completed_unadjudicated`；B 返回 2，嵌套 DRAW 进程以信号 24 退出。它证明运行与交付契约一致，不代表几何通过。
- 最终 Kernforge 全套测试：Node 207 项中 194 passed、13 skipped、0 failed；Python 93 passed。兼容补丁可在记录的 Kernforge 基线上通过 `git apply --check`。

另一台服务器开始真实增强前，还需确认 `consisqa`、Node、`bwrap`、DSH 依赖和 `DEEPSEEK_API_KEY` 均已就绪。不要在预检或验收中运行全部题的编译；本流程按单线程编译，并发上限 4。
