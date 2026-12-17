# 在自己的机器上扩充 OCCT 单题

在仓库根目录执行下列命令。只需要这个仓库、OCCT 的 Git 对象和本机依赖。无需克隆 kf、启动 Web 服务、导入数据库或取得往期实验目录。先做一题小规模验证，再扩大批量。B 是待修复的基线，F 是有来源记录的参考修复。

| 目的 | 入口 | 使用模型 |
| --- | --- | --- |
| 领题、找疑点 | `backlog`、[协作任务](augmentation-tasks.md) | 否 |
| 准备材料、集中构建、看进度 | `doctor`、`prepare`、`build`、`status` | 否 |
| 写新测试 | `generate` 或 `build --generate` | **是，会产生费用** |
| 复核与交接 | `verify`、`replay`、`check-suite`、`package` | 否 |
| 改题或维护下游 | [题目修正](issue-repair.md)、[kf 接口](kf-interface.md) | 否 |

所有子命令均可加 `--help`。安装依赖和下载上游源码需要网络。这里的“离线”指准备完这些依赖后不访问模型服务。

## 1. 准备环境

已验证平台为 Linux x86_64、Ubuntu 22.04。需要可创建用户和网络命名空间的 bubblewrap、libseccomp、系统 Python 3.10+ 和 C++ 工具链。容器、WSL 或学校服务器上先确认可以运行沙箱。原生 Windows 和 macOS 尚未验证。

在 Ubuntu 上可由管理员安装系统依赖。机器上已有这些包时跳过。

```bash
sudo apt-get update
sudo apt-get install -y git patch tar xz-utils build-essential cmake ninja-build \
  bubblewrap libseccomp2 python3 pkg-config tcl-dev tk-dev libfontconfig1-dev \
  libfreetype6-dev libglu1-mesa-dev libgl-dev libx11-dev libxext-dev libxmu-dev libxi-dev
```

使用已配置 shell 的 micromamba 创建**专用新环境**。锁文件固定 conda-forge 的包和 SHA-256。安装脚本会把该环境里默认的 `gcc`、`g++` 链接换为启动脚本，添加 `clang++-10`，以复现项目的头文件、链接器和旧 WOK 配置。它会拒绝覆盖自定义编译器。

```bash
micromamba create -y -n occt-augment -f augmenter/environment-linux-64.lock
micromamba activate occt-augment
python -m augmenter.install_toolchain
npm ci --no-audit --no-fund --prefix runtime/dsh
python -m backend.dataset
```

用本地现有的完整 OCCT 仓库时，直接设置 `OCCT_REPO`。全新机器可按下列方式准备。不带 `--depth` 或 `--filter`，以便解析历史 B 和 F。仓库内还带有部分派生基线的重建材料，保留 `research/occt-authoring-20261114/`。

```bash
mkdir -p data/dependencies
export OCCT_REPO="$PWD/data/dependencies/upstream.git"
git clone --bare https://github.com/Open-Cascade-SAS/OCCT.git "$OCCT_REPO"
python -m augmenter doctor --repository "$OCCT_REPO"
```

`doctor` 检查 Node 22、DSH 锁定版本、编译器、Tcl 链接、沙箱、Git 目录和可用磁盘。`--issue occt-26796` 可缩小编译器检查范围。若输出中 `partial_clones` 非空，仓库可能只有提交而缺源码文件。每道题所需的具体 Git 对象由 `prepare` 检查。若另有 kf 用的浅仓库，可在 `prepare` 后重复传 `--repository data/dependencies/occt.git`，完整上游放在第一个。省略参数默认只查这个浅仓库，可能缺 F。

## 2. 领题、准备、集中构建

先用 [任务清单](augmentation-tasks.md) 和协作记录选定尚未分配的题。下面以一道 DRAW 题为例。测试 C++ 可将 ID 改为 `occt-github-1601`。不要把已由同学完成的题再次发给模型。

```bash
mkdir -p data/tasks
python -m augmenter backlog --status augmentation
printf '%s\n' occt-26796 > data/tasks/mine.txt
RUN="$PWD/data/occt-first"
python -m augmenter prepare --repository "$OCCT_REPO" --root "$RUN" \
  --issues-file data/tasks/mine.txt --seed 20261214
python -m augmenter build "$RUN" --jobs 1
python -m augmenter status "$RUN"
```

运行目录必须是新路径。每行一个正式 ID，`#` 后是注释。`prepare` 保留随机种子决定的顺序，按 ID 文件筛选，默认排除已有增强记录的题。`--count` 默认为筛选后的题数。目标凑不齐会非零退出并保留阻塞原因。修改名单、构建超时或代码后，用新目录重新准备。运行目录和环境中有绝对路径，进行中的实验不要移动。

**30 题示例**适合负责整批的同学。多人分工时将 `unassigned.txt` 改成自己的清单，调小目标数。候补也要纳入分工。下面只执行准备和编译。

```bash
python -m augmenter backlog --status augmentation --format ids > data/tasks/unassigned.txt
RUN="$PWD/data/occt-batch-01"
python -m augmenter prepare --repository "$OCCT_REPO" --root "$RUN" \
  --issues-file data/tasks/unassigned.txt --seed 20261214 --count 30 --reserves 7 \
  --build-timeout 7200
python -m augmenter build "$RUN" --jobs 2
python -m augmenter status "$RUN"
```

- `--reserves` 是最多再选几道可用题。预检凑够目标和候补就停止。要排查清单中所有题，可把候补数设为名单长度。`preflight.json` 的 `decisions` 记录实际检查过的题。
- `--jobs` 控制同时处理的题数，默认 1。每题按 B、F 顺序构建，每侧 1 个编译任务，默认每侧超时 7200 秒。磁盘低于 30 GiB 时控制器停止派发。两侧源码和产物都会保留，先跑一题用 `du -sh "$RUN"/cases/*` 估算整批需求。
- 新推导的参考修复等需要额外验证时，按 `qualification_required` 重放原题。控制器核对任务、材料、补丁、两棵源码树、构建身份和库哈希。DRAW 做启动测试，C++ 用题目指定的库试编译和执行。失败时仅在生成前用同一名单的候补替换。
- 最后再全批检查一次。`status` 的 `cases[].preflight` 区分最初选题和候补。`last_verified_cohort`、`sample.txt` 和 `ready.json` 记录全批检查后实际入选的题。`ready` 表示可开始实验，几何准入仍需后续证据。

## 3. 生成与中断恢复

**只有确认题号、预算和材料可以发送给服务商后，才执行本段。** 增强器能看到已登记的邻域测试和支持材料，能双侧试跑。这与 kf 解题任务的公开范围不同。密钥由环境注入，避免在 shell 历史、作业脚本或仓库中保存。

```bash
read -rsp 'DeepSeek API key ' DEEPSEEK_API_KEY
echo
export DEEPSEEK_API_KEY
python -m augmenter doctor --for-generation --repository "$OCCT_REPO"
python -m augmenter generate "$RUN" --jobs 1
unset DEEPSEEK_API_KEY
```

模型配置在 [run_case.mjs](../augmenter/runtime/run_case.mjs)。当前使用 `deepseek-flash`，每题最多 150 个模型请求，生成并发最多 4 题。30 题的请求上限合计 4500，实际费用由 token 和服务商计费决定。`--jobs` 不限制总请求数。`generate` 先复查整批再启动模型。只有想让两阶段衔接时才用 `build "$RUN" --jobs 2 --generate`。模型失败或未得到候选后不自动换题。

长任务请在自己的作业系统或 tmux 中运行。常用观察命令如下。

```bash
python -m augmenter status "$RUN" --brief
python -m augmenter status "$RUN"
tail -n 20 "$RUN/progress.jsonl"
ISSUE=occt-26796
ls "$RUN/cases/$ISSUE"
```

`--brief` 每题一行。在构建阶段，`baseline` 表示 B，`patched` 表示 F。控制器按需统计正在编译的目录中已有的 `.o` 文件，显示最近的目标文件写入时间（UTC）。编译 F 时还会显示 B 的文件数供参考。两侧文件数可能不同，配置和链接期间也可能没有新文件。完成情况看构建回执和 `ready`。

看进度时分清两种状态。`agent_status` 保留 kf 对“是否发现修复的反例”的判断。例如 F 通过且判据仍待人工认可时，可能显示 `inconclusive_replay_or_oracle`。题库增强关注能否稳定区分 B 和 F。看 `sample_status` 区分尚无结果、无候选、待标准重放、重放失败和已验证。`verified` 表示有候选且标准重放通过。交付审核和正式准入仍需另外完成。

| 现象 | 查哪里、怎么处理 |
| --- | --- |
| 没有输出或连接中断 | `status` 根据控制器锁区分 `running`、`interrupted`、`failed`、`finished`。它不自动重启。长编译期间查看作业调度器和各题日志，状态变化按阶段记录。 |
| 缺 B 或 F | 查 `preflight.json` 的 `incomplete_sources`、`source_reconstruction_error`、`source_blocker`、`reference_blocker`。按[修题指南](issue-repair.md)补证据后重新准备。 |
| 缺产物、编译超时、原题判定失败 | 查各题 `build.log`、`build-*/logs/`、`qualify.log`、`reference-qualification.json` 和 `ready.log`。生成前可重跑 `build`。没有成功回执时，控制器复用输入完整的增量构建，输入不全的目录会以 `.incomplete-时间戳` 结尾保留。回执存在但文件损坏时保留现场，用新目录重建。 |
| 工具、输入或源码校验失败 | 验证当前提交、工具包和工作目录。切换终端后重新激活 `preflight.json` 中的 `conda_prefix`。不要手改哈希绕过检查。原运行仍可用原代码与原环境复核。 |
| 生成或验证中断 | 查 `run.log`、`augmentation/state.json`、`ledger/`、`summary.json` 和 `standard-validation.json`。确认预算后重跑 `generate` 仅处理原队列，已有摘要的题跳过模型。未完成的会话可能继续花费，部分异常需人工复核。已有摘要可单独运行 `verify`。 |
| 候选数为零或输入不一致 | 查看 `summary.json` 的 `status`、`input_differences` 和 `replay_differences`。后者记录独立重放与初次试跑之间的差异。状态里的 `without_candidates` 单列空结果，`verified_issues` 列出已有候选且标准重放通过的题。记录原因，不能将空结果记作已扩充。`requests_admitted` 是网关放行计数，不能当作账单。 |

## 4. 复核、交接与准入

`generate` 对有候选的题自动导出标准套件、双侧重放并检查重复。以下示例可单独复验，确认 `ISSUE` 是实际有候选的题。

```bash
python -m augmenter verify "$RUN" "$ISSUE"
python -m augmenter package "$RUN" "$ISSUE"
python scripts/integrate_verified.py --review "$RUN/review/$ISSUE"
```

交付 `review/<题号>/entry.json` 和 `verified.tar.xz`，附[交接记录](contributing.md)。归档含隐藏测试，仅通过课题组认可的渠道共享。不要提交完整运行目录、模型日志、源码树、密钥或构建产物。`package` 拒绝覆盖已有包，请保留前一次交付以便复核。

`--review` 在临时副本中验证来源、测试身份、独立重放、标准套件、准入规则与新清单，列出拟变更文件，不执行归档中的程序。审核人核对几何判据、输入合法性、相似性和 B/F 证据。在单独的工作分支上，确认接纳**首次增强**的题后才写入。已有记录的修正按[修题指南](issue-repair.md)处理，避免覆盖历史。

```bash
python scripts/integrate_verified.py --review "$RUN/review/$ISSUE" --write
python scripts/integrate_verified.py
python -m backend.dataset
python -m unittest tests.test_kf_consumer_contract
git status --short
```

核对变更后，趁 B/F 构建仍在，用 `check-suite` 复跑新登记的检查点和回归对照。归档成功与正式检查点准入分开统计。仅保留 CPU 上限、计划解释器或重复线索的候选可能没有新增准入。

## 5. 不调用模型的历史对照

`--include-registered` 只在给定题号文件时开放。这里使用一道有归档的 DRAW 题和一道 C++ 题。此例可能需要很长编译时间。

```bash
mkdir -p data/tasks
printf '%s\n' occt-25385 occt-23738 > data/tasks/replay.txt
RUN="$PWD/data/replay-pair"
python -m augmenter prepare --repository "$OCCT_REPO" --root "$RUN" \
  --issues-file data/tasks/replay.txt --include-registered
python -m augmenter build "$RUN" --jobs 1
python -m augmenter replay "$RUN" occt-25385
python -m augmenter replay "$RUN" occt-23738
python -m augmenter check-suite "$RUN" occt-23738 augment-occt23738_swap_operands
```

`replay` 核对归档、源版本、补丁与候选清单，使用本仓库的检查器比较旧、新 B/F 状态，结果见 `archive-replay.json`。只有早期登记记录而没有归档的题直接用 `check-suite`。它接受一个或多个已登记的增强检查点 ID，同时执行该题的 regression 对照，结果见 `integrated-validation.json`。这两条命令都保留编译产物。换工具链、修改题目或发现重放差异时写明版本和偏差，保留原证据。
