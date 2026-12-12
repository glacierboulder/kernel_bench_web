# OCCT 单题数据集

默认 [catalog.json](catalog.json) 包含 110 个单题、110 套默认检查和 60 套可选检查。默认检查共 904 条。75 条源码锁记录可以共享 Git 提交，但各自的工具链和来源仍须按 source_id 解析。历史上的 11 个非单题任务及其 13 个套件已放入 [archive/catalog.json](archive/catalog.json)，归档引用仍相对本目录解析。

## 按题查找

从仓库根目录运行。第一条命令核验整个发行清单，第二条输出单题的源码锁、工具链、检查点、实际运行路由、断言与增强记录。输出含隐藏答案，仅供研究者和评测端使用。

```bash
python3 -m backend.dataset
python3 -m backend.dataset --issue mantis-31470
python3 -m backend.catalog --archive
python3 scripts/integrate_verified.py
```

[singles.lock.json](singles.lock.json) 以 issue ID 为键。不要从目录名推测 ID。例如 `mantis-31470` 的目录是 [issues/occt-31470/1](issues/occt-31470/1)。

| 文件 | 用途 |
| --- | --- |
| 每题的 issue.json | 题面、公开材料白名单和源码 ID |
| 同目录 group.json | 任务 ID、预算、源码和默认套件引用 |
| 同目录 suite.json | 样例入口、输入、支持文件、超时、可见性和判据 |
| sources.lock.json 与 toolchains/ | 上游提交、物化树哈希、来源证据、编译器、Tcl、构建脚本和并发限制 |
| evaluation/cases/ 与 evaluation/runtime.json | 共享数据、脚本、历史判定路由。标准路由由 backend/occt_runtime.py 解析 |
| evaluation/augmentations.json | 67 题的增强来源、归档校验值、准入决定和部分本地复跑结果 |

DRAW 的断言名见 runner_options.expected_assertion_ids，预期值和容差见对应 Tcl 文件。C++ 的链接库、输入、输出标记、观测值及容差见 runner_options，部分判据由 C++ 程序执行。只有完成标记的检查仅证明执行完成。共享测试脚本不应直接公开整个目录，向模型导出材料应使用白名单。

## 本地依赖与 kf

`data/dependencies/` 被 Git 忽略。当前机器的 occt.git 是独立的浅仓库，含 73 个 source_id 对应的锁定树，专用 CMake 启动器位于 bin/。使用已有环境时，将以下前缀替换成对应路径。预检检查 Git 对象完整性、可执行文件和 C++ 链接 Tcl 的能力。WOK 的 Tcl 随 SDK 提供，另查 Ninja 等工具。预检不替代完整构建和几何复跑。

```bash
export CONDA_PREFIX=/data/kernforge/tools/mamba/envs/consisqa
export PATH="$PWD/data/dependencies/bin:$CONDA_PREFIX/bin:$PATH"
python3 -m backend.dataset --repository data/dependencies/occt.git \
  --prefix "$CONDA_PREFIX" --selection data/dependencies/selection.json
```

有不可用题时预检以 1 退出，并列出每题原因。只有完成全量清单验证后才会生成本次可用子集。当前缺少 NG-04R 和 NG-05T 两个外部派生基线，涉及 mantis-30082、30202、33541、31602、32850。对应的 Git bundle 文件名和 SHA-256 见 [外部证据清单](evaluation/provenance/external-evidence-archive.json)。将 BENCH_SOURCE_BUNDLES 指向包含这两个文件的目录可用于下次重建。不可用题保留在题库中。

核对预检输出后可独立导入子集。输出目录必须是新路径。当前机器应有 105 题。

```bash
out="$PWD/data/kf-pool"
python3 ../kf/scripts/benchmark/import-single-issues.py \
  --framework-root . --repository data/dependencies/occt.git \
  --conda-prefix "$CONDA_PREFIX" --output "$out" --compiler-jobs 2 \
  --experiment-selection data/dependencies/selection.json
python3 ../kf/scripts/benchmark/audit-single-issues.py "$out"
```

新机器需准备含完整对象的上游 OCCT 仓库。用 `scripts/prepare_single20_source.py` 重建 occt-single20 开头的派生版本，其他记录使用 `scripts/prepare_additional_source.py`。两个脚本均接收 `<source_id> --upstream-repo <仓库> --destination <暂存目录>/<source_id>`。然后运行 `python3 scripts/prepare_dataset_sources.py <上游仓库> <暂存目录>`。它只打包锁定提交和对应树、验证 Git 连通性，拒绝覆盖已有仓库。网页 worker 另用 `python3 -m backend.source_cache <source_id> --from-dir data/dependencies/occt.git` 按需导出并验证物化树。实验构建目录和运行日志不要放入题库。

## 样例准入与扩展

61 个此前登记的增强检查点与本次从 437 个归档候选中合入的 393 个检查点均计入默认总数。不能再将归档数加到总数中。44 个候选暂缓，其中 16 个依赖计划解释器、14 个基线超出 CPU 限额、7 个缺少配对记录、7 个标为相似。原始归档保持不变。admission 表示准入状态，native_replay 仅在本次实际复跑的样例上出现。

本次复用已有 B/F 构建，复跑 147 个 DRAW 和 1 个 C++ 增强样例。修复版全部通过。147 个基线为 geometry_fail，另一个 [occt-24429](issues/occt-24429/1/suite.json) 样例触发 OSD_SIGSEGV，原归档标为 geometry_fail，当前判定为 runtime_error。保留该检查和两种记录，统计时单独处理。其余候选的准入依据为原配对证据和静态核验。

新增单题时在 issues 下创建版本目录及三份清单，登记 catalog.json，复用或增加源码锁和工具链。新增 DRAW 样例须明确断言或完成判据，C++ 须列出链接库、输入及判定规则。公开原始入口与隐藏检查入口各自独立。可选套件仍在 evaluation/suites/，未发布的作者候选不自动注册。

1. 运行 `python3 -m backend.catalog` 并按[作者指南](../../docs/benchmark-authoring.md)校准基线、参考修复及负对照。
2. 有新的直接脚本归档时，先核对来源与配对证据，再用 `python3 scripts/integrate_verified.py --write` 生成样例。无参数模式只核对已有内容。
3. 运行 `python3 -m backend.dataset --write`，审阅 singles.lock.json 的逐题差异。再次运行无参数检查和 kf 审计。锁摘要覆盖题面、源码锁、工具链、冻结后的实际样例和运行代码，以及增强记录。共享运行代码变更可能影响多题。
4. 记录实验使用的仓库提交、锁文件、选题清单和真实运行结果。变更清单后使用新实验库，避免已有数据库的同版本冲突。

## 历史迁移记录

以下内容为以往发行时的快照，路径和数量以本页上方及当前索引为准。

The five multi-issue tasks use the following catalog group IDs.

- NG-04R-v2 — 新题 · OCCT 30082 / 30202 / 33541
- NG-05T-v1 — 新题 · OCCT 30082 / 31602 / 32850
- occt-bf-group-d9d310-21494-29807-31835 — 新题 · OCCT 21494 / 29807 / 31835
- occt-bf-group-b55-27310-27773-27252-oracle-v2 — 新题 · OCCT 27310 / 27773 / 27252
- occt-bf-group-b2613378-27780-27252-21494-v1 — 新题 · OCCT 21494 / 27252 / 27780

The bundle includes pinned source-lock records, evaluator assets, provenance, and toolchain profiles. It contains no checkout or runtime cache. The two original Git bundle archives and machine-local raw run evidence are preserved in an external archive; their hashes and restore placeholder are recorded in evaluation/provenance/external-evidence-archive.json. Workers prepare the locked source cache from a local Git repository. Mantis suite case paths are canonicalized in the catalog and mapped at freeze time to evaluator dispatch keys.

Each new group is runnable independently from its group manifest and compatible suite. See [directory and identity mapping](NAMING_MAP.md) and [historical validation evidence](evaluation/provenance/integration-validation.json). Validate the bundle with python -m backend.catalog.

## Authoring and acceptance

The single authoring source is the [OCCT benchmark construction and acceptance guide](../../docs/benchmark-authoring.md). It includes the end-to-end author workflow, Agent patch acceptance criteria, manifest structure, current suite counts, and portable validation commands. The [catalog format section of the main authoring guide](../../docs/benchmark-authoring.md#清单格式与目录结构) is the authoring reference; the schemas remain the exact field contract.

The [augmentation index](evaluation/augmentations.json) lists the registered checkpoints and verified examples by issue. Augmented material sits in `augmented/` alongside the corresponding case files.

## Single-issue expansion of 2026-11-03

The twenty `occt-single20-*` tasks add 80 required checkpoints. All 160 frozen B/F executions completed. The defective original case fails on each B baseline, and every required F checkpoint passes. Calibration also rejects 61 reference-side negative controls.

The [qualification report](../../CADAI/tmp/kernel_bench_web_report/occt_single20_authoring_20261103.md) records task identities, geometric predicates, reference limitations, and evidence. The [machine-readable matrix](../../research/occt-single20-authoring-20261102/qualification-matrix.json) links each result to its preserved log. M33639 uses a verified older working commit as its geometric positive reference.

Use `scripts/prepare_single20_source.py` to reconstruct the new locked baselines from existing upstream Git objects. Derived baselines include their inverse source patch and exact Git commit object in `evaluation/provenance/single20/`.

## 2026-11-05 去重单题与目录调整

`groups/new/` 已调整为 `groups/single/`；五个三 issue 原组合题移至 `groups/multiple/`。现有 30 个单题保持身份，新增 12 个去重单题，因此 single 目录共 42 道不同 issue，multiple 目录保留 5 个组合题，legacy 保留 7 个任务；全 catalog 共 54 issue versions、54 tasks、55 suites、19 source identities。

去重按规范 issue ID，重复的 30082、21494、27252 各只新增一个 single task。采用拆分前 catalog 首次出现的成员版本，保持该版本的 B baseline；不合并不同 baseline 的检查点。未选版本仍在 multiple 中保留。新 task ID 为 `occt-single-<number>`，suite ID 为 `occt-single-<number>-checks@1`，suite 路径为 `evaluation/suites/single/occt-<number>/1.json`。旧 suite 仍位于 `evaluation/suites/new/`，其身份、定义和历史快照保留。

| Issue | 选用版本 | 来源 group | 检查点 |
| --- | --- | --- | ---: |
| mantis-30082 | 2 | `NG-04R-v2` | 4 |
| mantis-30202 | 2 | `NG-04R-v2` | 4 |
| mantis-33541 | 2 | `NG-04R-v2` | 4 |
| mantis-31602 | 2 | `NG-05T-v1` | 4 |
| mantis-32850 | 1 | `NG-05T-v1` | 4 |
| occt-21494 | 1 | `occt-bf-group-d9d310-21494-29807-31835` | 5 |
| occt-29807 | 1 | `occt-bf-group-d9d310-21494-29807-31835` | 7 |
| occt-31835 | 1 | `occt-bf-group-d9d310-21494-29807-31835` | 6 |
| occt-27310 | 1 | `occt-bf-group-b55-27310-27773-27252-oracle-v2` | 6 |
| occt-27773 | 1 | `occt-bf-group-b55-27310-27773-27252-oracle-v2` | 5 |
| occt-27252 | 1 | `occt-bf-group-b55-27310-27773-27252-oracle-v2` | 5 |
| occt-27780 | 1 | `occt-bf-group-b2613378-27780-27252-21494-v1` | 5 |

新增 single suites 继承各自来源当前 suite 中该 issue 的全部检查点、runner options、support files 和哈希固定的运行依赖，共 59 条（16 original、31 neighborhood、12 regression）。M27310 使用 geometry-v2 的 d308；覆盖参考仍待确认时保留 INCONCLUSIVE，拆分不授予新的几何通过资格。

当前 54 个 task 引用 54 个不同 suite，共 274 条 required checkpoint：42 个 single tasks 为 179 条，5 个 multiple tasks 为 73 条，7 个 legacy tasks 为 22 条。全部 55 个注册 suite 共 290 条（91 original、139 neighborhood、60 regression），包括未被当前 task 引用的旧 B55 oracle-v2 的 16 条。这里累计 suite 清单行，single 与 multiple 存在复用覆盖，不能视为独立几何 case 数。

[机器可读拆分来源](evaluation/provenance/single-split-20261105.json) 记录选择、未选版本、目录移动和检查点映射。本次执行清单、材料冻结及路由测试，没有重建 OCCT、重放几何或调用模型。路径变化会改变公开任务材料哈希；已有数据库的同 ID/version 再导入可能触发冲突，应按现有冲突保护逐项处理，不清库或覆盖历史结果。本次未修改运行数据库。


## 2026-11-10 作者候选材料全面复核

新增的八道作者候选位于既有 issue/group/suite 目录结构中，但**未加入默认 catalog 或默认 source lock**，不自动上架、不默认排队。候选引用集中在 `benchmarks/occt/evaluation/provenance/authoring-20261110/candidate-registration.json`（相对项目根目录）。默认题库身份和计数保持不变。候选仍需构建适配、Linux 冻结重放、几何覆盖和资源标定。详见项目根目录下 `research/occt-authoring-20261110/audit-v2/全面核查报告.md`。
