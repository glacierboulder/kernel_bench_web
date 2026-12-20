# 修正已有题目

把复现记录和修题改动分开保存。先定位出了问题的那一层，再决定改哪些文件。版本、来源与判据要求见[作者指南](benchmark-authoring.md)。

## 从一条异常记录开始

下面以 `occt-24429` 为例。原归档将一条 B 侧运行记为 `geometry_fail`，原生执行时记录了 `OSD_SIGSEGV` 并判为 `runtime_error`。两者对实验结论的含义不同，不能据此直接删除题目或修改预期。

```bash
ISSUE=occt-24429
mkdir -p data/tasks
python3 -m augmenter backlog --clue native_replay_discrepancy --format json
python3 -m backend.dataset --issue "$ISSUE" > "data/tasks/$ISSUE.json"
```

读单题的 `issue`、`group`、`suite`、`source_id` 和 `resolved`。从上游报告确认几何操作、输入、错误现象和最早有证据支持的执行阶段。机制不清时保留未知状态。核对 B 的 commit、物化树哈希、工具链、F 的来源及参考补丁摘要。F 只用于校准，解题者的 patch 仍针对 B。

按[增强教程](augmentation.md)准备环境并定义 `OCCT_REPO`。以下只做离线构建和复核。

```bash
printf '%s\n' "$ISSUE" > data/tasks/repair.txt
RUN="$PWD/data/review-24429"
python -m augmenter prepare --root "$RUN" --repository "$OCCT_REPO" \
  --issues-file data/tasks/repair.txt --include-registered
python -m augmenter build "$RUN" --jobs 1
python -m augmenter replay "$RUN" "$ISSUE"
python -m augmenter check-suite "$RUN" "$ISSUE" \
  augment-64a91228cb0eaf1763ab0e9022b7bcca56768589debd53bab756dd2b77f4537e
```

分别检查 `cases/<题号>/archive-replay.json` 和 `integrated-validation.json`。若一条命令因结果不符返回非零，保留回执，并在构建可用时独立执行另一条。对比原归档、标准检查器、登记后的原生检查器使用的脚本、输入、判据和错误分类。检查原始断言是否完成、哪个操作先抛异常、退出信号以及 F 和 regression 对照。不要把段错误、缺库或墙钟超时归为几何失败。

## 常见原因与修改边界

| 现象 | 先核实 | 修正与复验 |
| --- | --- | --- |
| 取不到基线 | 锁定 commit、完整 Git 对象、派生包及 SHA-256 | 补齐源码后重做预检。外部包位置见[任务说明](augmentation-tasks.md)。 |
| 没有可靠 F | 原报告、上游修复内容、适用父提交、已有 provenance 中的 B/F 对应关系 | 核实自然后续 commit 或可追溯的派生补丁。先确认原题能区分 B/F，保留参考选择的证据。 |
| 输入校验不通过 | 公开材料白名单、文件哈希、路径、几何有效性、操作数顺序 | 修正缺失材料或构造方法。需要同一输入时冻结一次再复用，两侧核对实际操作数。 |
| 判据不可信 | 缺陷对应的观察量、预期值与容差、单位、返回状态、负对照 | 用能区分缺陷的性质重新校准。确保错误实现确实被拒绝，正确实现和回归对照通过。 |
| 标准重放通过，原生重放失败 | 同一 B/F 上的断言名、脚本转换、加载的库、执行完成标记和异常 | 定位适配器或样例差异。修改共享代码时列出所有受影响的题并复验。 |

未登记的上游候选可用 `python -m augmenter.discover_upstream --repository "$OCCT_REPO" --output data/tasks/upstream.json` 在本地 Git 历史中搜索。查阅候选提交和实际差异后，再用 `prepare --upstream-candidates data/tasks/upstream.json` 试验。自动搜索依赖题号与提交信息，不保证找到正确修复。不能仅凭补丁可应用或 F 可编译确认修复成立。

## 保存证据与提交

1. 题面、原始公开输入或 B 改变时按版本规则新建题目版本，更新 catalog 引用。已有来源文件和历史归档应可追溯。公开材料不得包含参考补丁、隐藏判据和私有执行路径。
2. 记录 original 的缺陷、neighborhood 的变化维度与适用的 regression 对照。按[统一运行时](unified-occt-runtime.md)核对 DRAW 或 C++ 路由。对候选检查点复核输入合法性、独立 B/F 结果、标准重放和原生重放。
3. 先用 `python3 -m backend.catalog` 验证清单。更新题库后用 `python3 -m backend.dataset --write` 重建逐题摘要并审阅差异。若修改了已登记归档推导的材料，同步审查导入逻辑和原始证据。仅改自动生成的 Tcl 会在下次核对时产生偏差。
4. 按[协作与验收](contributing.md)复查并交接。说明仍未复现的结果、共享改动影响的题和实际验证的环境。仅修文档或增强控制器时无需重写数据集锁。

### occt-544 子进程修订

题目标识保持 `occt-544@1`，公开复现脚本增加输入就绪和运算完成标记。旧默认任务 `occt_boolean_single_544@1` 和套件 `occt-single-544@1` 可在提交 `1d1c5615` 查阅。新版默认任务 `occt_boolean_single_544_v2@1` 选择 `occt-single-544@2`。按 issue ID 重新导出新评测，旧运行继续使用原快照，勿把旧任务 ID 重定向到新判据。

八例子 DRAW 由导入器传入 Tcl 路径，子进程 CPU 软限 4 秒、硬限 5 秒，墙钟上限 7 秒。原例采用 57 秒 CPU 软限和 75 秒墙钟上限。日志记录退出原因、用时和两条输出流的尾部。只有子进程正常退出且依次确认输入、求解和检查完成后，才允许判定结果有效性。超时、缺输入、无结果、落盘或检查异常都不能证明几何失败。用 `python3 scripts/integrate_verified.py` 核对原归档到脚本的转换，用 `python3 -m backend.dataset` 复核冻结摘要。共享驱动也参与每题摘要，更新驱动后须重新导出题池。

仅对显式声明 `cpu_limit_regression_v1` 的检查点，输入验证通过、运算已开始且尚未完成时的 SIGXCPU 才能作为性能退化证据。子进程还需唯一的终止记录和输入就绪输出。单纯墙钟超时、其他信号、异常输出和缺失证据保持未决。24161 的两个变换例和原例使用同一输入验证与运算标记。声明 CPU 回归的 DRAW 检查点沿用原有 CPU 软限（case_timeout_seconds 减 3 秒），墙钟保护使用检查点的 timeout_seconds。这样即使进程因并发等待调度，CPU 判据也保持不变。

早期本地诊断使用锁定基线 3e80fad1779e 的已有 DRAW 构建，八例均加载输入后触发 4 秒超时。将题库参考补丁涉及的 ShapeUpgrade_UnifySameDomain.cxx 单独编译成动态库，预加载到同一构建后，八例均完成、16 条断言通过。该对照仅验证执行路径，未重建完整参考版本，不据此改写历史归档或评分。
