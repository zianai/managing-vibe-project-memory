# 参与维护

欢迎提交可复现的问题、改进建议和小范围修复。项目的使用方法见 [README](README.md)，协议入口见 [SKILL.md](SKILL.md)。

## 从问题到分支

- 小改动可以直接发 PR。涉及协议、兼容性、新依赖或发布内容的变更，建议先在 [Issue](https://github.com/zianai/managing-vibe-project-memory/issues) 说明使用场景、预期收益和代价。
- 报告缺陷请给出版本或提交号、系统、Python 与 Git 版本、最小复现、预期和实际结果。安全问题先联系维护者约定私下沟通渠道。公开材料只使用脱敏或合成样例。
- 维护者在主仓库推送任务分支。外部贡献者先 fork，将自己的 fork 设为 `origin`，原仓库设为 `upstream`。两者都向原仓库的 `main` 提 PR。

从最新的主线创建独立工作树。下面以维护者为例，fork 贡献者将前两行中的 `origin` 换为 `upstream`。分支名和空闲路径按任务调整。

```bash
git fetch origin main
git worktree add --no-track -b fix/example ../memory-example origin/main
cd ../memory-example
git status --short --branch
```

一个任务分支同时由一人或一个 Agent 写入。接手时先核对现有工作树、未提交修改、分支和最新提交，再依据 PR 中的验证记录和剩余事项继续。保留来历不明的改动。合并后先确认成果可恢复、工作树干净且无人使用，再用 `git worktree remove` 回收。

## 改动与验证

- 协议变化同步规则、[字段参考](references/field-reference.md)、模板、检查器和回归用例。新增场景更新 `SKILL.md` 路由。保留只读检查、排他创建和路径保护。
- 核心 YAML 只支持协议规定的结构。项目专用字段使用 `x_*`，复杂内容使用引用文件或支持的不透明扩展块。
- 修复缺陷时，保留能在修复前失败的最小用例，覆盖成功与拒绝路径。验证旧记录能否继续使用。修改指令时检查新会话恢复、风险判断和记录维护。

在工作树根目录使用 Python 3.10+ 与 Git 运行以下检查。测试项目放在独立临时目录。

```bash
python3 -B -m unittest discover -s tests -v
python3 -B evaluation/run_eval.py
git diff --check
git diff --cached --check
```

CI 运行确定性测试和[离线 Memory Eval](evaluation/benchmark.md)。结果只覆盖用例实际检查的行为。评估模型能否在新会话正确接手，需要另行安排人工实验。先确认数据权限和成本预算，固定任务、基线、提示和评分标准，记录模型版本、重复次数、失败样本与成本。常规 PR 无需调用模型。未测的能力请标为未验证。

## 提交与评审

1. 只暂存本次改动，核对 `git diff --cached`。排除凭据、业务数据、个人路径、缓存、测试工程和原始私有对话。面向用户的变化在 [CHANGELOG.md](CHANGELOG.md) 的 Unreleased 下记录。
2. 按目的提交，用 `git push -u origin HEAD` 推送任务分支。早期讨论可用 Draft PR。填写变更影响、验证命令和结果、未覆盖边界及下一步。
3. 核对最新提交的 CI。请未参与实现的人或 Agent 在独立上下文复核差异、风险和关键用例，记录被评审的提交号、结论与遗留问题。独自检查时注明自检。改动后重新验证受影响的结论，高影响工作遵循[正式评审规则](references/continuity-kernel.md)。
4. 维护者核对 CI、评审结果和兼容性后决定是否合并。合并与发布分别决定。

## 手工发布

1. 从已合并且 CI 通过的 `main` 选定提交，核对上一个标签以来的差异。修复、向后兼容的新增能力、破坏性变更分别优先考虑补丁、次要、主要版本。单独判断协议与 schema 是否变化，记录迁移要求。
2. 通过 PR 将 Unreleased 中待发布条目移至对应版本，列明影响、升级方法和已知限制。合并后在最终发布提交上重跑上述检查，核对 CI 和发布文件。
3. 获得发布授权后，维护者在确认的提交上创建并推送新标签，手工创建对应 GitHub Release，复核标签指向和发布说明。已发布标签保持不变，后续修复另发版本。
