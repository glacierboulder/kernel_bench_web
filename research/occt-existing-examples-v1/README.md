# OCCT 40 题现有样例统一格式

这是供出题人和评测维护者核验的**数据包**，不是一次实验，也不是新题库。每道题一个 JSON，C++ 和 DRAW 两种样例用同一组字段记录。原程序、模型输入、容差和验收逻辑仍以所给压缩包为准；本目录不替换它们、不产生新邻域，也不改动正式评测入口。

**先看 [40 题核验清单](核验清单.md)**。核验只读这些文件即可，不需要装 OCCT。尚未提 PR，请核验后再决定是否接入正式仓库。

## 阅读入口

| 入口 | 用途 |
|---|---|
| [逐题清单](核验清单.md) | 给人看。点击题号跳到[中文样例明细](样例明细.md)，逐一核对原例、邻域与对照的判据和容差。 |
| [机器索引](index.json) | 给脚本读。遍历 `issues[].file`，然后遍历每题的 `examples`。共 40 道题、159 项；不是 159 道新题。 |
| [字段规范](schemas/issue.schema.json) | 检查每题 JSON 的形状。相同字段不代表相同算法，输入不强行改成同一种语言。 |
| [锁定范围](scope.json) | 师哥清单中的 40 个题号、对应套件和原例入口，及用来复核的压缩包、目录清单指纹。 |

## 每个样例怎么读

- **身份：** 同时看题号、套件版本和样例 `id`。不同题可能都把检查命名为 `original`。`category` 是原例、邻域或回归；`visibility`、`required` 沿用原清单。**整包是评测端资料**，含隐藏样例和期望，不应直接给被测模型。
- **用什么输入：** `input.program` 是原检查入口；`argument_files` 按原传参顺序保留；`fixtures` 是样例引用的几何输入；`parameters` 解释该变体的输入或参数。程序本身构造形状时，外部文件列表可以为空。`suite.support_files` 属于整套测试，不能把它们全算成每个例子的输入。
- **怎么算对：** `checks` 分别列量名、预期、原容差、适用条件及原入口中的行号（从 1 起）。预期可以是数值、布尔值、上下界或原公式。遇到“先构造成功才检查体积”“允许明确拒绝”等分支，应连同 `when`、`notes` 阅读，**不能**把所有条目一律按无条件数值相等来判。这里只整理现有规则，不是新的打分器。
- **容差怎么读：** `tolerance.comparison` 中的 `<` 和 `<=` 表示满足条件；`reject_if_gt` 表示仅在误差严格大于阈值时，**这条比较**才拒绝。后者用于 28366 方盒对照的两个面积：误差等于阈值不会被拒绝，若误差为 `NaN`，原比较也不触发拒绝，这不代表整个样例通过。读取工具遇到不认识的取值应报不支持，不能默认为 `<=`。
- **有没有跑：** `run_status: not_run`、`actual: null` 表示本次没有实测；不等于实测为 0、没通过或已经通过。原脚本记录完成或退出状态，也不自动变成几何正确。
- **怎样追溯：** 资产路径相对原库的 `benchmarks/occt/`，附字节数和 SHA-256。原运行器名称、选项、阈值或标记在 `runner`、原套件和被引用的源码中。数据包不复制模型或运行程序；需要原文件时使用同一份压缩包。

## 建议先核验的三题

1. [25242](cases/occt-25242.json)：在原例中，形体有效、只有一个实体、体积约 1000、重心 X 约 25，是不同的检查。切换变体时看它自己的期望，不套用原例数值。
2. [23214](cases/occt-23214.json)：核对两个输入模型的顺序，再核对截交结果的边数、总长和有效性；原 C++ 入口和运行方式不变。
3. [544](cases/occt-544.json)：有原输入和结束标记，却没有判定几何结果对错的比较。样例照常收录，`checks` 为空，标记 `no_geometry_oracle`。不补造标准。

## 可选的静态复核

在本目录用 Python 3.11 或以上执行以下命令。它们只比较清单、文件、行定位与哈希，不会编译、启动 DRAW、运行原 C++、请求模型或发布变更。第一条默认只读；仅维护者需要重新生成时才显式加 `--write`。

```powershell
python tools/normalize.py --source 'D:/下载2/kernel_bench_web-main (1).zip'
$env:OCCT_FORMAT_SOURCE = 'D:/下载2/kernel_bench_web-main (1).zip'
python -B -m unittest discover -s tools -v
```

机器读取示例（从本目录运行，仅加载 JSON）：

```python
import json
from pathlib import Path

def load(name):
    return json.loads(Path(name).read_text(encoding="utf-8"))

for item in load("index.json")["issues"]:
    for example in load(item["file"])["examples"]:
        print(item["id"], example["id"], example["spec_status"], len(example["checks"]))
```
