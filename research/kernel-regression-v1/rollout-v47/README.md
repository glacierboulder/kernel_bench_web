# M28690 和 M30092 普通解析截线回归

在 ws01 用已有可信 Git 镜像物化两个锁定源码树。GCC 与 G++ 均为 13.3.0，CMake 3.28.3，Tcl 8.6.14，构建参数为 `-O0 -DNDEBUG`。两次构建在独立目录依次运行，每次的编译并发为 2。完整日志留在 ws01 的 `~/cad-bench-experiment/regular-final-section.h1NgN7bg`。 [M28690 源码](receipts/m28690/output/source.json) · [M30092 源码](receipts/m30092/output/source.json)

| 题目 | 锁定身份 | 构建耗时 | 专项与通用结果 |
|---|---|---:|---|
| M28690 | `occt71-28690-b-f5b7241978a9` | 293.585 秒 | 3 个健康件通过，1 个错误件拒绝。通用 6/6 通过，六个错误件均拒绝。 |
| M30092 | `occt73-30092-b-798a95ed9b10` | 304.320 秒 | 3 个健康件通过，2 个错误件拒绝。通用 6/6 通过，六个错误件均拒绝。 |

## 几何判据与实测

两题都要求在 y=z=0 上连续覆盖 x∈[−1,2]，长度为 3。分别核对实际直线支撑、端点、完整区间、BRep 有效性和相邻顶点连接，长度和位置限为 10⁻⁷。独立参考取自平面方向与有界区间，而非 OCCT 输出。 [事先冻结的解析预期](../rollout-v41/candidate-controls.json)

- **M28690** 的输入由一片平面和两片横向平面组成，其中一片在 z∈[2,3]，因此只有落在 z∈[−1,1] 的一片参加求交。原生截线和解析整段均通过。将正确线段拆出一条长 0.01 的合法短边仍通过。在离正确支撑线 0.125 的地方额外加入同样长 0.01 的短边被拒绝。 [专项回执](receipts/m28690/entry-check/workspace/output/specialist.json) · [通用回执](receipts/m28690/output/common-six.json)
- **M30092** 的两片共面面片确实只共享原点的同一个拓扑顶点。原生结果由两条边相接，总长为 3。独立整段和在原点连续分段均通过。平移 0.125 后的等长结果因支撑错位被拒绝，截短到 2.75 的结果因端部缺失被拒绝。 [专项回执](receipts/m30092/entry-check/workspace/output/specialist.json) · [通用回执](receipts/m30092/output/common-six.json)

两项专项均使用仓库 `cpp_case_v1` 单项执行器，标准空工作区由专项目标自行创建输出目录。九份实际合成 BREP 经写出及重读后生成正式判定。本地已复核两个证据清单中的 29 个文件哈希。每个身份的专项和通用六项实际链接的 11 个 OCCT 库指纹逐项一致。 [M28690 工件及回执哈希](receipts/m28690/output/evidence-index.json) · [M30092 工件及回执哈希](receipts/m30092/output/evidence-index.json)

## 登记与覆盖

新增两个显式选择的可选专项，分别绑定各自的锁定构建。原 `28690-control` 和 `30092-control` 继续按原套件单列。现在 **55/55** 个锁定源码身份均有通用六项和至少一个已校准专项。165 条登记检查中，**55 条通过校准、27 条校准未通过、83 条未执行**。 [版本台账](ledger.json) · [登记项台账](registered-items.json)

```bash
python3 -B research/kernel-regression-v1/rollout-v47/verify_coverage.py
```
