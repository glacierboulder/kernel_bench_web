# 历史迁移记录

历史章节保留当时的数量与路径。当前版本请查阅[单题数据集](README.md)。


## 2026-12-27 · OCCT 单题复判

正式 110 题共 1,224 个必测检查点。AF102 子集共 1,193 个，其中原例 106 个。
从增强归档恢复 27032、28388 已经验证的 19 项，重放摘要见
[evaluation/provenance/revalidation](evaluation/provenance/revalidation)。
GitHub 1644 的三个偏置题和 1634 的奇点题混入了 12 项 Coons 曲面检查。
原始样例保留，准入表按题号、检查点 ID 和脚本 SHA-256 标记排除，重新生成时核对三者。

- 27310 的 d308 在原有四个断言通过且仅剩覆盖未决时，再验证两圆柱裁剪范围内的三维交线和两侧参数曲线。覆盖阈值 0.0005 为输入面容差的六分之一。坏基线被拒绝，官方修复通过，离线复判的 14 个正负校准符合预期。可在 tests/test_closeout.py 复核缺段、重复、反向、周期和输入绑定。
- 27227 的距离脚本先清除旧值，只接受本次获得的有效距离，对画极短边时的特定异常单独处理。原阈值不变，复测 680 个见证点，相关补丁 13 项均过。26796 体积循环单独使用标量，避免覆盖 Tcl 数组。原先缺失的两组各 7 项重放均通过。
- 31835 的两份已绑定脚本只在完整输出证明超限时认定失败。复核四项的实测值约为 1.525e-6，限值为 2e-7。25828 和 GitHub 1702 的 C++ 协议从完整输出流提取，保留有界日志尾。25828 重放的六项得到完整失败证据。
- 候选程序执行期间有证据的超时计为运行失败，保留超时原始记录。GitHub 1702 原例在规定的 42 秒 CPU 预算内超时，延长后的成功只用于诊断。28492 的 12 项超时均有 SIGXCPU。编译、外层监控超时或证据缺失仍需排查。

可运行 `python -m backend.dataset` 和 `python scripts/integrate_verified.py` 分别检查发布锁与归档再生成结果。以上重放数字来自此次校准和历史补丁复判。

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

八道作者候选已集中到 `benchmarks/occt/candidates/<issue-id>/1/`，使用独立的任务与源码配置，**未加入默认 catalog**，不自动上架、不默认排队。候选引用集中在 `benchmarks/occt/candidates/candidate-registration.json`（相对项目根目录）。默认题库身份和计数保持不变。候选仍需构建适配、Linux 冻结重放、几何覆盖和资源标定。详见项目根目录下 `research/occt-authoring-20261110/audit-v2/全面核查报告.md`。
