# 协作与验收

从项目约定的基线提交建工作分支。认领前和交付前各运行一次 `python3 -m augmenter backlog`。在课题组已有协作渠道写下题号、负责人、基线提交和目标。候补也要认领，避免两个批次都向模型发送同一题。

## 分工

- 扩充样例的同学按[增强教程](augmentation.md)生成 `review/<题号>/`，提交测试设计和两侧证据。允许提交有明确原因的失败记录。
- 修题的同学按[修题指南](issue-repair.md)定位来源、环境、输入或判据问题。先保存可重现的反例，再给出改动与影响范围。
- 审核人检查参考修复、输入和断言是否独立可信，在完整题库上预览差异。统一维护共享索引和锁文件可以减少多人修改同一 JSON 的冲突。

## 每题交付模板

```text
题号与负责人
起点提交、题目和套件版本
目标或疑点、可复现步骤
B 的 source_id、commit、树哈希
F 的来源、commit 或参考补丁 SHA-256
工具链、环境和资源限制
样例差异、输入合法性、预期断言与容差依据
实际完成的预检、编译、B/F 结果和回归对照
交付包位置、归档 SHA-256、关键回执
异常、未覆盖范围和建议下一步
```

请标明哪些步骤没有执行。几何结果以断言、输入和运行证据为准。不要把测试数量、编译成功或脚本退出码当作几何验收。

## 审核和合并

1. 解读 `entry.json`，核对 `verified.tar.xz` 的哈希与来源。用 `python3 scripts/integrate_verified.py --review <交付目录>` 在临时副本中预览新增题。发现相似、超时或缺证据的样例时，保留诊断并复查准入决定。
2. 审核后按[增强教程](augmentation.md)在工作分支上写入，用 `check-suite` 验证准入样例和 regression 对照。遇到已有增强记录的题，单独评审修订方案，不覆盖原包。
3. 在仓库根目录运行以下只读检查。检查新增和改动文件的范围，尤其是共享判定代码、公开材料白名单、隐藏答案、版本与摘要。涉及 kf 消费路径时再做[真实导入与审计](kf-interface.md)。

```bash
python3 -m backend.catalog
python3 scripts/integrate_verified.py
python3 -m backend.dataset
python3 -m unittest tests.test_kf_consumer_contract
git diff --check
git status --short
```

合并时一并提交题目改动和配套的受控证据，留下最终提交号和未解决事项。`data/`、编译产物、运行数据库、模型日志、私有配置、密钥和 `node_modules` 留在各自机器。交付包包含隐藏样例，只在受控研究范围内传递。
