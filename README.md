# OCCT 几何内核修复题库

本仓库维护单题数据集、测试样例增强流程和评测工具。**扩充或修正题目只需要本仓库**，另备 OCCT 上游源码与编译环境。kf 从正式题库导入题目。Web 服务是可选组件。

| 要做的事 | 从哪里开始 |
| --- | --- |
| 领取待扩充的题，查找需复核的题 | [协作任务与问题线索](docs/augmentation-tasks.md) |
| 在新机器编译、写测试、恢复中断、提交结果 | [样例增强教程](docs/augmentation.md) |
| 定位错误、核实修复参考和几何判据 | [题目修正指南](docs/issue-repair.md) |
| 交付给课题组、审核、合并 | [协作与验收](docs/contributing.md) |
| 读取题面、检查点和源码，供 kf 消费 | [单题数据集](benchmarks/occt/README.md) · [kf 接口约定](docs/kf-interface.md) |
| 构造新题、维护判定逻辑 | [作者指南](docs/benchmark-authoring.md) · [运行时](docs/unified-occt-runtime.md) · [增强协议](augmenter/PROTOCOL.md) |
| 部署和调试已有 Web 框架 | [Agent Bench Web](docs/web.md) · [部署](docs/deployment.md) |

## 先看题目与进度

以下命令在仓库根目录执行，使用 Linux 上的 Python 3.10+，无需模型密钥、OCCT 编译环境或 Web 服务。

```bash
python3 -m backend.dataset
python3 -m augmenter backlog --status augmentation
python3 -m augmenter backlog --status validation
python3 -m augmenter backlog --clue any
python3 -m backend.dataset --issue occt-26796
```

2026-12-17 整理时，[单题索引](benchmarks/occt/singles.lock.json)包含 110 题、75 条源码锁和 904 个默认检查点。[增强记录](benchmarks/occt/evaluation/augmentations.json)覆盖 67 题，其中 60 题至少有一个增强检查点获准入，7 题还要复核。余下 43 题尚无增强记录。后续以命令输出为准。

## 仓库分工

- `benchmarks/occt/` 存放正式题库、清单、来源证据和评测材料，含隐藏判据。
- `augmenter/` 是数据集专用的 Test Augmenter。统一入口为 `python3 -m augmenter`，源码来源与目录说明见[开发说明](augmenter/README.md)。
- `backend/` 提供题库解析、冻结和执行代码，`scripts/` 提供源码准备及审核入库工具。`runtime/dsh/` 锁定模型客户端依赖。
- `research/` 保存研究材料。部分源码重建依赖 `research/occt-authoring-20261114/`。旧的试跑方案在 [docs/archive/augmentation](docs/archive/augmentation/)。
- `tests/` 是离线测试。`data/` 存放本机实验、缓存和未审核交付，不随 Git 分发。

普通完整克隆已包含所需文件。沿用旧的稀疏检出时，补齐增强实验相关目录。

```bash
git sparse-checkout add augmenter backend benchmarks/occt docs research/occt-authoring-20261114 runtime/dsh scripts tests
```

题库包含研究者使用的修复参考与隐藏检查。向解题模型提供材料时只使用审核过的公开导出。
