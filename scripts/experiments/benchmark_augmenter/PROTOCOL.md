# OCCT 增强流程与协议扩展

题库的 `run_case.mjs` 是单题入口。`full_dsh.mjs` 启动完整版 DSH，写入请求并挂载 `augmenter-bundle`。生成器、双侧试跑、trial 和提交复用 KF Test Augmenter。B 是修复前构建，F 是锁定的参考修复构建。

## 运行增强

从 `kernel_bench_web` 根目录执行。使用已有的 `consisqa` 环境、相邻的 `kernforge` 仓库和已安装的 DSH。将运行目录、单题 ID 和选题文件分别填入 `RUN`、`ISSUE`、`ISSUES_FILE`。运行目录须尚不存在，选题文件每行一个 ID。

```bash
conda activate consisqa
AUGMENTER=scripts/experiments/benchmark_augmenter
python "$AUGMENTER/prepare.py" --root "$RUN" --seed 20261206 --count 1 --issues-file "$ISSUES_FILE"
python "$AUGMENTER/freeze_implementation.py" "$RUN"
```

检查 `preflight.json` 的 `selected` 和 `decisions`。准备单题 B/F 构建，若 `qualification_required` 为真，再跑参考资格验证。这两步在模型网关启动前退出。

```bash
node "$AUGMENTER/run_case.mjs" "$RUN" "$ISSUE" build
node "$AUGMENTER/run_case.mjs" "$RUN" "$ISSUE" qualify  # 仅在资格验证必需时执行
```

实际增强需配置 `DEEPSEEK_API_KEY`。单题用 `node "$AUGMENTER/run_case.mjs" "$RUN" "$ISSUE" run` 生成候选并做独立 B/F 重放。查看 `cases/$ISSUE/summary.json` 和候选目录中的 `independent-replay.json`，再按 [README 的导出步骤](README.md#导出去重与合入)验证标准套件并去重。整批执行时，预检按需要设置 `--count`，用 `python "$AUGMENTER/batch.py" "$RUN" --no-pilot` 串起构建、资格验证、增强和候选验证。

### Agent 工具

在 DSH 工作区读 `/workspace/input/request.json` 的 `public_tests`。大写参数换成请求或上一条命令返回的 ID。

```bash
python /workspace/agent-tools/public-original.py TEST_ID --side both
python /workspace/agent-tools/preview-draw-strategy.py /workspace/tests/generator.py --paired
python /workspace/agent-tools/preview-draw-strategy.py --submit TRIAL_ID SAMPLE_ID
```

- 公开原题支持 `--side B`、`F` 或 `both`。每侧记录执行状态、判定和日志，按公开合同核对。仅确认完成的用例没有几何结论。
- DRAW 预览逐样例返回 B/F 状态。提交复用已保存的 trial，可用 `--expect '{"count": 1}' --basis '依据'` 补充断言，核对结果为「一致」「不一致」或「无法核对」。用 `--inspect TRIAL_ID SAMPLE_ID --side patched` 查看 F 侧详情。
- C++ 候选用 `python /workspace/agent-tools/preview-cpp.py /workspace/tests/candidate.cpp` 做双侧预览，再按 DSH 提示将 `cpp` 条目和固定断言写入 `/workspace/output/result.json`。候选以准入、独立重放和标准套件结果为准。
- C++ 每条候选最多提交 12 项断言。用 `preview-cpp.py --check /workspace/output/result.json` 检查条目和固定工作区路径，输入文件路径从 `argv` 读取。DRAW 要独立比较多个操作时，每次从相同材料重新加载或构造操作数。
- DRAW 若在两侧独立构造时得到不同的操作数，可先构造一次，用 `bsave` 保存到 `/workspace/tests`。在生成器样例的 `input_files` 声明文件名，再用 `restore` 从该位置加载。双侧试跑和正式回放复用同一份锁定文件，仍核对实际操作数和原断言。

## 接入新题

1. **先补题库数据。** 在现有 catalog、group、suite 和源码锁中登记单题、B 源码和可验证的 F 参考。沿用 `draw_case_v1`、`cpp_case_v1` 或已有历史路由。登记原题脚本、公开输入及依赖。DRAW 按原合同声明 `expected_assertion_ids` 或 `expected_failure_lines`。C++ 登记 `inputs`、`libraries` 和 `stdout_contains`。保留原判据、容差和超时。材料布局见 [共用运行时说明](../../../docs/unified-occt-runtime.md)。
2. **检查导出的合同。** 单题跑预检，查冻结任务和 `public-original/manifest.json`。确认测试 ID 可路由、依赖齐全，agent 只看到允许公开的材料和日志。已有适配器能表达的题只需补数据。遇到新 runner 或新执行表现，再扩展现有适配器，复用通用状态并保留原因码和原始值。无法识别的状态返回「无法核对」。
3. **性能题显式绑定合同。** 现有 CPU 回归规则读取公开记录里的 `qualification_policy: cpu_limit_regression_v1`、`expected_baseline_signals: [24]` 和 `timeout_seconds`。B 达到合同认可的 CPU 上限且 F 通过几何断言才成立。生成的 Tcl 样例须在样例行设置 `performance_checkpoint_id`。当前导出器已传递信号和预算。新性能题还需在 KF 的 `scripts/benchmark/public_original.py` 补齐 `qualification_policy` 的导出，再冻结该题。缺依赖和墙钟超时沿用各自状态。
4. **用最小回放验收。** 核对新题 B/F 回执，通过公开入口实跑一次双侧。新增状态或判定规则时，用一条固定样例核对预览、候选准入、独立重放和标准套件。工具包或实现变化时冻结新身份，保留旧记录及仍有效的构建。
