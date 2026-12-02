# M28492 普通有界平面截线专项

本轮归档 ws01 上已经完成的精确锁定构建、单项执行和通用六项回执。锁定源码为 `occt71-28492-b-176a7959209e`，提交 `176a7959209e938a9b57a6eb900f4a5488829e43`，物化树 SHA-256 为 `32df374b44fcc8ac207c773605812369623c3228bee4b422d5843bbbec4dc89c`。Linux x86_64 上使用现有 GCC 13.3.0、CMake 3.28.3、Tcl 8.6.14 和 `-O0 -DNDEBUG`。DRAWEXE 和 TKTopTest 均构建成功，编译耗时 305.181 秒。 [源码回执](receipts/output/source.json) · [工具链](receipts/output/toolchain.json) · [构建回执](receipts/output/build-receipt.json)

## 正式结果

两张普通相交的有界平面分别位于 z=1 和 y=−1。它们的 X 方向公共区间为 [0,4]，正确截线从 (0,−1,1) 到 (4,−1,1)，长度为 4。检查以 10⁻⁷ 核对直线支撑、端点、完整裁剪区间和真实顶点连接。合法合并或分段保持同一连续几何区间。

| 工件 | 读回长度 | 正式判定 |
|---|---:|---|
| OCCT 原生截线 | 4 | 通过 |
| 解析整段 | 4 | 通过 |
| 两条合法分段 | 4 | 通过，共用 x=1.75 的分段顶点 |
| 多出一段 | 4.25 | 拒绝，越出右端 |
| 等长错位 | 4 | 拒绝，支撑线沿 Y 偏移 0.25 |
| 重复覆盖 | 8 | 拒绝，两条不同拓扑边各覆盖 [0,4] |

六份 BREP 已写出、重读并进行本地哈希核对。专项通过仓库的 `cpp_case_v1` 单项执行器运行，标准空工作区自动建立输出目录。同构建通用检查 6/6 通过，六份错误对照全部被拒绝。专项和通用检查实际链接的 11 个 OCCT 库指纹完全一致，ws01 证据清单中的 16 个文件均已在本地复核。 [专项回执](receipts/entry-check/workspace/output/specialist.json) · [通用六项回执](receipts/output/common-six.json) · [工件和回执哈希](receipts/output/evidence-index.json)

完整构建日志留在 ws01 的 `~/cad-bench-experiment/m28492-regular.sIahmjpS/rebuild-full-log/output`。首次构建的首条错误仍未定位，具体停点见 [前序记录](../rollout-v45/README.md)。

## 登记与覆盖

本地登记为显式选择的 `occt-28492-bounded-section-version-regression@1`。旧 `28492-control` 仍按原默认套件单列。本轮范围为上述普通平面截线。已覆盖 **53/55** 个锁定源码身份。163 条登记检查中，**53 条通过校准、27 条校准未通过、83 条未执行**。 [版本台账](ledger.json) · [逐项台账](registered-items.json)

```bash
python3 -B research/kernel-regression-v1/rollout-v46/verify_coverage.py
```
