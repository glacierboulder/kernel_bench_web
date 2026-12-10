# Benchmark Augmenter 使用指南

本目录是 OCCT 题目邻域样例的离线生成、B/F 评测和独立重放流程。历史试跑方案见 [试跑方案](../../../docs/benchmark-augmenter-pilot-plan.md)。已登记检查点、验证样例和去重状态统一见 [增强清单](../../../benchmarks/occt/evaluation/augmentations.json)。

新会话可直接使用[全面增强启动提示词](../../../docs/benchmark-augmenter-launch-prompt.md)。

单题运行、agent 的 B/F 工具和新题接入见 [OCCT 增强流程与协议扩展](PROTOCOL.md)。

## 前提与边界

- 从项目根目录运行，使用已有 Conda 环境 `consisqa`。`run_case.mjs` 从当前 Node 进程和 `CONDA_PREFIX` 取运行时路径；`bwrap` 当前要求位于 `/usr/bin/bwrap`。迁移前检查目标机的这三项路径以及相邻的 Kernforge 项目。
- 项目目录旁需要 `kernforge/`；运行时直接调用其源码及 Test-Augmenter 工具。项目内 `runtime/dsh/node_modules` 须已有可用的 DSH。不得假定旧实验目录长期存在，新实验必须使用独立的运行目录、冻结输入和构建。
- 使用完整 DSH headless profile 及 DeepSeek 官方接口，环境中需已有 `DEEPSEEK_API_KEY`。不要打印、记录或提交密钥。当前模型名为 `deepseek-flash`，每题上限 150 次模型请求；实际费用、数量及可用模型需在新实验前确认。学校网络可能需要已有代理配置。若需安装依赖，先征得用户同意。
- `prepare.py` 只选现有 runner 或历史路由可运行、能找到锁定 B 和参考 F 的单 Issue 题目。优先使用哈希匹配的补丁；若题库已登记 F 提交，也可核对本地提交及已登记的 Git 树，冻结 B/F 差异，并直接从该 F 提交展开源码。历史可用版本、候选修复和正式上游修复按题库来源区分。运行适配、B 和 F 的阻塞原因分别写入 `preflight.json`。脚本不会自动排除增强清单中已完成的题目。`--count` 是最多选中的兼容题数；候选耗尽时可能少于该数。
- 要只预检指定题目，传入 `--issues-file`，文件每行一个 issue ID，支持 `#` 注释；脚本保留种子顺序，只准备清单中的题目。仓库内 `benchmarks/occt/evaluation/handoff/augmenter-40-issues.txt` 是 40 题清单。
- 批处理当前一次编译一题，DSH 最多并发 4 个，每次构建最多 1 个编译任务，剩余磁盘低于 30 GiB 时跳过新构建；这些值在脚本中固定。全面运行可能产生大量 API 消耗和构建文件，启动前按选题数与服务器资源评估。实验数据留在独立 `data/` 运行目录，不提交账本、日志、构建或密钥。

## 选题与冻结

下面命令以 `RUN` 和随机种子为例。运行目录必须不存在，预检不可恢复为半成品目录：

```bash
cd /home/wz/CADAI/OCCT_kernel_bench_web
RUN="$PWD/data/benchmark-augmenter-NEW"
SEED=20261206
conda run --no-capture-output -n consisqa python \
  scripts/experiments/benchmark_augmenter/prepare.py --root "$RUN" --seed "$SEED" --count 9999
```

只跑 40 题清单时，把 `--issues-file benchmarks/occt/evaluation/handoff/augmenter-40-issues.txt --count 40` 加到命令中。`selected` 是可运行题目；缺参考或材料的题会留在 `decisions` 并计入排除数，不会静默消失。

`selection.json` 记录原始候选、种子、顺序和 catalog 哈希；`preflight.json` 记录逐题适配结果、选择结果及冻结材料。`9999` 是让预检扫描当前全部候选，并非承诺都能运行。若只扩充其他题目，**启动任何 DSH 前**，对照增强清单过滤 `preflight.json` 的 `selected`，将排除的条目及原因写入同一文件的独立字段，并保留原 `selection.json` 和 `decisions`。确认过滤后非空、各选题只出现一次、预期试跑题位于首位。不要对已启动 DSH 的题补抽或替换；已启动但没有样例的题仍计入统计。遇到额外不兼容题应保留明确原因，不得静默跳过。

## 正式批次：直接启动全部选题

全面增强无需首题门控。预检和过滤选题后，先冻结实施代码，再用 `$codex-long-jobs` 在宿主环境启动全部选题；无需持续轮询。按技能当前的 SKILL.md 确认一次 `running`，记录任务名、PID、日志、状态文件和跟踪命令。任务名须唯一。

```bash
conda run -n consisqa python scripts/experiments/benchmark_augmenter/freeze_implementation.py "$RUN"
/home/wz/.codex/skills/codex-long-jobs/scripts/codex-long-jobs start \
  --name augmenter-batch-UNIQUE --log "$RUN/batch.log" \
  --success-pattern '^BENCHMARK_AUGMENTER_BATCH_FINISHED$' --delivery auto --viewer none -- \
  conda run --no-capture-output -n consisqa python \
  scripts/experiments/benchmark_augmenter/batch.py "$RUN" --no-pilot
```

默认不带 `--no-pilot` 的 `batch.py` 保留旧试跑模式：第一题必须先完成独立重放、产生合格候选并通过标准入口验证；`after_pilot.py RUN PILOT_STATE` 可在前台长任务中等待首题后启动这个模式。只有在调试新环境或流水线发生影响结果的变更时，才需要另行安排首题试跑。无论哪种模式，最终成功标记只说明控制流程结束，单题状态仍需查 `batch-summary.json`。已有生成结果不要在重试时覆盖：DSH 的请求账本、attempt、原始测量和回执都要保留；`implementation.json` 与 `dependencies.json` 锁定运行时文件，改变后应按新实验身份处理，不得伪装成同一配置续跑。

## 导出、去重与合入

每题 `summary.json`、`candidates/` 和 `independent-replay.json` 保存候选及独立重放。控制器在有候选时依次执行 `export_standard.py`、`verify_standard.py` 和 `duplicate_check.py`，产出 `standard-suite/`、`standard-validation.json` 和 `duplicate-audit.json`。必要时可手动复核：

```bash
conda run -n consisqa python scripts/experiments/benchmark_augmenter/export_standard.py "$RUN" "$ISSUE"
conda run -n consisqa python scripts/experiments/benchmark_augmenter/verify_standard.py "$RUN" "$ISSUE"
conda run -n consisqa python scripts/experiments/benchmark_augmenter/duplicate_check.py "$RUN" "$ISSUE"
conda run -n consisqa python scripts/experiments/benchmark_augmenter/summarize.py "$RUN"
```

去重程序结合输入资产哈希、实际构造和操作脚本、断言及已登记题目进行保守比较。`duplicate` 不新增分数点；`assertions_merged` 表示增强已并入已有检查点；`same_input_review_assertions`、`same_candidate_input_review_assertions` 和 `needs_comparison` 必须继续比较，不能自动当作新输入。`different_input` 也需要核实对应原题的场景和候选间重复。当前识别规则针对试跑题目，并非任意新题的通用几何等价证明；应为新题补充可复查的程序比较，不能仅靠样例名称或参数标签。

候选间比较优先使用独立 B/F 回执。直接 DRAW 操作按完整命令、操作边界和有序操作数比较。C++、声明式计划和包含不透明 Tcl 块的试跑按冻结执行身份比较。索引的 `recorded_workload` 字段给出比较依据、代表候选及组大小。它只覆盖本题已记录的候选；与原题的语义去重仍需有可比较的原题证据。用 `duplicate_check.py --examples INDEX_JSON` 可从已归档的回执重算索引。

正式合入前，确保输入和操作合法、必要断言实际执行、B 的目标断言确实失败、F 全通过，并独立重放；按实际几何测量输出精度设置容差。输入重复但断言有增量时合并到原检查点，否则不重复计分。`integrate_candidates.py` 和 `integrate_32578.py` 是本次试跑的导入工具，不是任意题的通用自动合入器；对新题先适配、检查资源引用、断言和 suite 的 `support_files`。新增正式检查点须能在没有历史实验目录的情况下运行。

合入后用项目的材料冻结和真实 suite-driver 在 B/F 上验证；`verify_integrated.py RUN ISSUE CHECKPOINT...` 现按本次试跑的 suite 路径约定工作，新题若布局不同须适配。还要验证受影响的原检查点和 control，在增强清单里登记每题新增场景及实际断言。不要将探索阶段测得但最终未断言的性质写成得分点。最终报告区分不兼容、无有效样例、重复、增强原断言、新增检查点和失败原因，并汇总可核对的请求数、费用、时间及磁盘用量；缺失用量不得按零计算。

已验证样例按题存放在现有样例目录的 `augmented/`。清单的 `archive` 路径相对清单文件。用 `tar -xJf 归档路径 -C 回放目录` 解包后，将匹配的 B/F 构建回执和 `source-job` 放在解出的 `cases/题目ID/` 下，再用本节的 `verify_standard.py` 复跑。

## 单题完成后的自动清理

先完成该题去重、正式套件合入以及受影响检查点的 B/F 验证。更新原断言后，重新运行 `duplicate_check.py`，使审计记录体现 `assertions_merged`。`verify_integrated.py` 除所选检查点外，还会验证套件中 `regression` 检查点在 B 和 F 上均通过；全部成功后自动调用 `cleanup_case.py`。清理前要求标准验证和去重记录齐全，所有 `different_input` 和 `assertions_merged` 对应的正式检查点均已在同一份 `integrated-validation.json` 中验证通过，且锁定源码提交和参考补丁可重建。若有未决去重项、只验证了部分检查点、回归检查未通过或缺少重建材料，则跳过清理并输出原因；失败题保留现场。对基线本应失败的其他回归题，须先按该题真实契约适配验证方式。

已完成验证但清理被中断时，可在确认没有其他进程使用该题构建和源码后重试：

```bash
conda run -n consisqa python scripts/experiments/benchmark_augmenter/cleanup_case.py "$RUN" "$ISSUE"
```

该脚本只删除当前题目的 `build-baseline/build`、`build-patched/build` 和 `source-job` 内指定的源码副本、临时 Git 仓库及归档，保留候选、日志、账本、公开材料、参考补丁及验证回执，并写入 `cases/$ISSUE/cleanup.json`。重复调用已完成清理是安全的；未生成候选或尚未完成正式合入的题目不会自动清理。清理后再次执行 B/F 重放前须重新准备源码并编译；不要在运行中或仍需这些构建时手动调用。
