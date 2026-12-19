# 增强器内部协议

操作者从[增强教程](../docs/augmentation.md)开始。下方命令只用于 DSH 沙箱内部。B 为锁定基线，F 为题目记录的参考修复。增强器可查看邻域样例并双侧试跑，解题模型使用另一套材料边界。

## 从试跑到正式检查点

1. 公开原题按自身断言、失败签名或完成标记解释。没有几何断言的完成标记只能证明执行完成。
2. DRAW 和 C++ 候选需要可复核的固定判据。比较 B/F 时必须能在两侧确认输入合法，输入、脚本、判据、验证器和材料清单摘要一致。常规候选须在 B 上完成并有断言失败，在 F 上全部通过。
3. 显式 CPU 回归有独立规则。只有合同规定了信号和预算、B 达到约定的 CPU 限额且 F 通过时才能作为这类证据。缺文件、崩溃、结果不完整和墙钟超时均需单独报告。
4. 使用独立工作目录再次运行，再用标准套件重放。比较同题已有候选的执行记录和断言，保留相似性依据。归档可以包含尚不支持原生导入的样例。正式准入还要审核输入、判据与原生回归对照。

## Agent 工具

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

1. **先补题库数据。** 在现有 catalog、group、suite 和源码锁中登记单题、B 源码和可验证的 F 参考。沿用 `draw_case_v1`、`cpp_case_v1` 或已有历史路由。登记原题脚本、公开输入及依赖。DRAW 按原合同声明 `expected_assertion_ids` 或 `expected_failure_lines`。C++ 登记 `inputs`、`libraries` 和 `stdout_contains`。保留原判据、容差和超时。材料布局见 [共用运行时说明](../docs/unified-occt-runtime.md)。
2. **检查导出的合同。** 单题跑预检，查冻结任务和 `public-original/manifest.json`。确认测试 ID 可路由、依赖齐全，agent 只看到允许公开的材料和日志。已有适配器能表达的题只需补数据。遇到新 runner 或新执行表现，再扩展现有适配器，复用通用状态并保留原因码和原始值。无法识别的状态返回「无法核对」。
3. **性能题显式绑定合同。** 现有 CPU 回归规则读取公开记录里的 `qualification_policy: cpu_limit_regression_v1`、`expected_baseline_signals: [24]` 和 `timeout_seconds`。B 达到合同认可的 CPU 上限且 F 通过几何断言才成立。生成的 Tcl 样例须在样例行设置 `performance_checkpoint_id`。在套件的 `runner_options` 中声明策略、信号和时限，导出器自动传给原题。CPU 时限为墙钟时限减三秒。原生评测还要验证输入和操作阶段，详见[复验记录](../docs/augmentation-tasks.md#原生复验)。缺依赖和墙钟超时沿用各自状态。
4. **用最小回放验收。** 核对新题 B/F 回执，通过公开入口实跑一次双侧。新增状态或判定规则时，用一条固定样例核对预览、候选准入、独立重放和标准套件。工具包或实现变化时冻结新身份，保留旧记录及仍有效的构建。
