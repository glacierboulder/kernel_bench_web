# 数据集专用 Test Augmenter

使用说明见[增强教程](../docs/augmentation.md)。运行 `python -m augmenter --help` 查看入口。工具内部命令、试跑和断言规则见[协议](PROTOCOL.md)。

## 来源

本仓库的 `scripts/experiments/benchmark_augmenter` 原先直接调用 kf。2026-12-17 将实验控制器移到这里，并从 `glacierboulder/kf` 提交 `06a8c631d2a2b14ca56a9990e885af5fe01e3f47` 提取实际使用的实现。以下路径以该提交为准，日常运行无需访问它。

| 当前目录 | 来源与范围 |
| --- | --- |
| `public/` | `scripts/benchmark/prepare-dataset.py`、`compiler_resources.py` 的单题构建和导出部分，`public_original.py`、`public_original_native.py`、`draw-public.py`。 |
| `runtime/` | 原项目的 `src/campaign-support` 测试生成、DRAW 校验和策略，`execution`、`evaluation`、`agents/generator-preview`、`contracts`、`model`、`memory`、`runtime/extensions` 等相关依赖。单题控制、完整 DSH 调用、候选重放和准入来自本题库。 |
| `preset/` | `presets/test_augmenter-sdk-minimal` 的提示与工具。包含原增强流程对 DRAW 辅助脚本和参考说明的补充，准备时加入本地 `public_original.py`。 |
| `../runtime/dsh/` | 本仓库的 npm 锁文件与安装目录。未分发 `node_modules`。 |

保留 `kernforge.*` 协议标识、探索提示、模型请求上限、双侧验证和独立重放。导入改为包内相对路径，生成器由显式的 DSH 适配器启动。去除了原项目的修复、迭代和临时重编译入口。相同内容的公开输入别名按路径排序，消除不同 Python 哈希种子引起的材料漂移。脚本字节、路径、实现摘要和构建超时可以与旧运行不同。抽样重放验证已有候选，无法保证重新生成的样例逐字相同。

## 维护导航

- `prepare.py` 读取正式题库和本地 Git 对象，准备 B/F、原题和既有邻域材料。`freeze_implementation.py` 固定预检结果、控制器、运行时、标准检查器及工具包。历史运行目录保留原实现和绝对路径，不直接迁移。
- `prebuild.py` 选出完整队列。`runtime/run_case.mjs` 校验输入与产物，按显式模式构建、验证参考、检查启动或生成。`batch.py` 只在整批验收通过后调度生成，`progress.py` 管理单写入锁和状态。
- `runtime/replay.mjs` 将候选复制到独立目录，对照两侧输入、脚本与判据。`export_standard.py`、`verify_standard.py`、`duplicate_check.py` 和 `archives.py` 负责标准重放、查重、打包和历史对照。`verify_integrated.py` 使用题库的冻结接口和 `sandbox_replay.py` 检查原生套件。`runner.tcl` 用于导入受支持的直接脚本。
- `../scripts/integrate_verified.py` 是独立的入库审核步骤。`../scripts/experiments/legacy_augmentation/` 只保留早期研究脚本。下游接口见 [kf 约定](../docs/kf-interface.md)。

从项目根目录在增强环境执行。DSH 协议测试连接本地模拟服务，C++ 测试使用临时小工程和 bubblewrap。完整 Web 回归另需 Web 依赖和源码缓存。

```bash
python -m unittest discover -s tests -p 'test*augment*.py'
node --test tests/*augment*.mjs
python -m unittest tests.test_kf_consumer_contract
python scripts/integrate_verified.py
python -m backend.dataset
```
