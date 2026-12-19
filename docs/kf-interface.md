# kf 单题访问约定

**稳定边界在正式数据和读取接口。** kf 可以独立重构解题系统。本仓库的增强器不导入 kf，kf 也无需导入 `augmenter`、读取研究归档或了解生成过程。这里约定当前消费路径，方便研究者在改题时检验影响。

| 用途 | 入口 | 约定 |
| --- | --- | --- |
| 枚举题目 | `benchmarks/occt/catalog.json` 的 `groups` | 按 `(id, version)` 解析 `kind=single` 且只有一个 member 的题组。保留原始 issue ID。kf 对规范化 ID 去重。 |
| 关联题目、源码、套件 | `backend.catalog.validate_bundle(root)` | 返回 `groups`、`issues`、`sources`、`suites`。按 group 引用解析 issue/version、source_id 和 evaluation_suite。源码锁保留 commit、树摘要、provenance 与工具链。 |
| 读题面 | `backend.catalog.public_task(bundle, group)` | 返回题面、公开卡片、B commit 和套件引用。不能向解题模型透出私有检查点、判据或路径。 |
| 解析执行路径 | `backend.occt_runtime.configuration(root, suite)`、`backend.freeze.freeze_evaluation` | 按 checkpoint ID 关联实际 case、runner、分类及执行材料。kf 导入器会筛除缺少运行配置的题。 |
| 核对发行内容 | `benchmarks/occt/singles.lock.json`、`python3 -m backend.dataset` | 逐题定位文件、工具链、默认检查点和冻结摘要。`--issue ID` 输出含私有判据，限研究者使用。 |

工具链的 `executables`、`tools_directory`、`compiler_output_directory`、Tcl 版本及部分旧套件的 `evaluator_directory` 会影响导出。按 manifest 引用找路径，不能从题号猜目录。例如 `mantis-31470` 的正式目录为 `issues/occt-31470/`。公开 original 按类别及可选的 `public_scopes` 导出，源 suite 的原始可见性标签不足以独立决定公开范围。其他检查点保持隐藏。

## 变更原则

- 保持读取函数的调用方式、必需字段和相对路径语义。增加可选信息时检查公开边界。修改必需字段、身份规则或可见性语义时与消费者同步调整，并更新相应 schema 和契约测试。
- 分别记录接口版本、题库 Git 提交、题目和套件版本、逐题摘要。新增样例可能改变摘要与数量。复现实验时固定所用提交和选择清单，消费代码不要硬编码题量、排序和版本号。
- 运行目录、`preflight.json`、模型会话记录、审核包布局和增强模块内部函数都可以独立调整。当前 kf 的 `index.local.json` 使用 `kernforge.single-issue-pool.v1`，含本机绝对路径，在接收环境重新导出。

## 验证方式

在题库根目录执行，无需安装 kf。

```bash
python3 -m backend.dataset
python3 -m unittest tests.test_kf_consumer_contract
```

实际联调才需要 kf。按[数据集依赖说明](../benchmarks/occt/README.md)准备 kf 可用的 OCCT 对象库以及 `selection.json`。预检若有不可用题会返回 1，先逐题核实原因和筛选范围。使用新输出目录。

```bash
KF_ROOT=../kf
OUT="$PWD/data/kf-import-check"
python3 "$KF_ROOT/scripts/benchmark/import-single-issues.py" \
  --framework-root "$PWD" --repository "$PWD/data/dependencies/occt.git" \
  --conda-prefix "$CONDA_PREFIX" --compiler-jobs 1 --output "$OUT" \
  --experiment-selection "$PWD/data/dependencies/selection.json"
python3 "$KF_ROOT/scripts/benchmark/audit-single-issues.py" "$OUT"
```

本轮用 kf 提交 `06a8c631d2a2b14ca56a9990e885af5fe01e3f47` 的导入和审计脚本核验了 105 题，包含 109 条公开 original、775 条其他隐藏检查，哈希校验通过。其余 5 题在本机缺外部基线。此检查没有执行几何测试或模型推理。分享前仍要审阅公开内容，完整输出包含私有 evaluator。

## 监督执行的退出证据

WOK 与标准 CMake 构建助手都经模块级 `run(command, cwd, timeout)` 执行。WOK 默认限时 3600 秒，沿用 `BENCH_COMPILER_JOBS`，命令显式给出 Conda 的 C++ 头文件路径。外部监督器可在加载已核验的助手后统一接管 `run`，实施本批资源上限并保留完整编译日志。默认助手仅保留日志尾部，墙钟超时终止本次命令所在进程组。请同时核对外层监督器和作业总时限。

评测先看检查点的 `phase`、`status` 和 `oracle_ran`。C++ 编译错误、启动失败、进程信号、DRAW 交付的错误题号或自相矛盾的完成记录都不能证明几何失败。超时优先于输出中的完成标志。记录中的 `cpu_limit` 表示 SIGXCPU，`wall_timeout` 表示墙钟截止，其他信号保留进程返回码。DRAW 需连同 `raw_result` 里的进程和断言日志一起检查。子进程超时本身没有证明数值断言成立。运行器更新后须重新导出任务和固定评测器。
