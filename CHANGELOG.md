# 变更记录

发布版本与记录格式分别管理。下列 3.0 系列版本均使用协议 3.0、schema 3。

## Unreleased

- 接手指南明确检出根目录、指定任务和决策依据。遇到缺证或同级冲突时先暂停受影响的工作，裁决后对照已安装的实现选择下一步。协议 3.0、schema 3 和项目模板保持兼容。
- 初始化预检区分记录不存在与路径不可访问。无法核实保护范围时停止，不给出手工操作清单。CI 增加 Ubuntu Python 3.14。
- 修正交接实验的分组，单列脚本生成的模拟通知。评分器拒绝重复键，保留 JSON 字符串中的 Unicode 分隔符，并细分决策、实现和下一步的命中情况。
- 自定义 `AGENTS.md` 仍需人工合并。初始化预演会在其他前置检查通过后列出保留文件和缺失文件，并提示如何核对模板。预演和实际初始化仍返回 `2`，不会改写项目。
- 离线 Memory Eval 增加自定义入口保护及独立 Git 克隆的任务与决策恢复检查。补测自动维护段、手写规则、其他任务保护和缺失引用。
- 增加[多轮产品决定复核方法](README.md#多轮交接时复核产品决定)和[五轮合成实验](evaluation/benchmark.md#continuity)，覆盖决定替代、原文缺失、同级冲突和裁决后的恢复。
- 增加[跨工具只读接手示例](README.md#换工具接手时先做只读核对)和[交付可靠性实验](evaluation/benchmark.md#delivery)，支持检查合成任务的最终答复、证据和风险，并离线复算配对结果。
- 发布[短入口](evaluation/benchmark.md#recovery-pilot)和[跨工具按需读取](evaluation/benchmark.md#routing)的合成样本、评分方法与结果。短入口仅供实验。

## [v3.0.3](https://github.com/zianai/managing-vibe-project-memory/releases/tag/v3.0.3) · 2026-12-12

### 记录保护与归档恢复

- 初始化和归档会核对所有活动任务的保护路径，包括大小写别名。Git 归档在移动前用临时索引核对文件清单。源文件未跟踪、目标会遗漏文件或无法确认保护范围时，操作会停止（[#17](https://github.com/zianai/managing-vibe-project-memory/pull/17)）。
- 归档保留历史记录中的有效引用。全量检查发现新增错误时，工具会尝试回滚。归档成功时会报告仍存在的错误数（[#13](https://github.com/zianai/managing-vibe-project-memory/pull/13)、[#15](https://github.com/zianai/managing-vibe-project-memory/pull/15)）。
- 统一当前 Git 声明的生成和校验规则，按项目相对路径逐个核对文件，兼容 Git 预组合的 Unicode 文件名。补充评审、授权和完成条件检查，提示未识别的风险原因（[#14](https://github.com/zianai/managing-vibe-project-memory/pull/14)、[#17](https://github.com/zianai/managing-vibe-project-memory/pull/17)）。
- 更新命令与字段说明，加入[离线 Memory Eval](evaluation/benchmark.md)、CI 检查及[维护指南](CONTRIBUTING.md)（[#12](https://github.com/zianai/managing-vibe-project-memory/pull/12)、[#16](https://github.com/zianai/managing-vibe-project-memory/pull/16)）。

### 从 3.0 系列旧版升级

更新完整技能目录后，无需重新初始化项目。请用新版执行只读全检，覆盖活动任务和历史归档。旧版通过的记录可能出现新错误。

```bash
python3 "<skill-dir>/scripts/project_memory.py" check "<project-root>" --full
```

- 任务开关使用未加引号的 `true` 或 `false`。`protected_paths` 使用路径字符串列表。非空 `active_task` 必须指向现有活动任务。
- 凡触发校验的评审均须注明真实的 `mode`。任务的 `authorization_basis` 不接受 `ok` 或 `yes`。缺少幂等键的计划操作会阻止任务声明完成。请按[字段参考](references/field-reference.md)核实原始证据，无法确认时留待复核，避免补造历史记录。
- 工作树声明须覆盖每个指定文件。涉及独立嵌套仓库时，请进入对应仓库重新生成声明并复核。

### 归档注意事项

- 归档只更新[协议记录中的路径](references/continuity-kernel.md#archiving)，保留笔记、决策正文和其他历史归档的原文。请根据 `WARNING` 人工检查仍指向旧位置的链接。
- 在 Git 项目根目录先确认 `git rev-parse --is-inside-work-tree` 输出 `true`，并使用准确的 `work/archive` 目录名。稀疏检出隐藏必要的忽略规则时，请在完整检出中重试。
- 先用 `archive --dry-run` 预览。实际归档后重新运行 `check --full`。预演无法排除并发修改或内容过滤器的影响，提交前请核对暂存清单，避免强制加入私有文件。若归档返回 `3`，请停止操作，根据 `RESIDUE` 和 `BACKUP` 提示检查未恢复的文件。

## [v3.0.2](https://github.com/zianai/managing-vibe-project-memory/releases/tag/v3.0.2) · 2026-10-19

- 增加字段参考和 `project_memory.py subject`，可生成绑定 Git 提交、工作树或文件摘要的主体记录。
- 增加 `project_memory.py archive`，支持预览归档、迁移任务、更新引用和清理相关恢复焦点。

## [v3.0.1](https://github.com/zianai/managing-vibe-project-memory/releases/tag/v3.0.1) · 2026-10-19

- 调整风险关键词提示与归档历史声明校验。显式风险字段仍约束最低风险等级。
- 初始化与检查共用 YAML 读取逻辑，修复注释、列表和引号处理，兼容项目根目录上层的符号链接。
- 恢复内核回归测试并接入 CI。

## [v3.0](https://github.com/zianai/managing-vibe-project-memory/releases/tag/v3.0) · 2026-10-19

- 首次发布最小连续性内核。通过 `AGENTS.md`、`project/state.yaml` 与活动任务的 `task.yaml` 恢复工作，按需补充决策、交接、评审和证据。
- 提供安全初始化、聚焦检查和全量检查。正式结论绑定具体验证对象，按工作风险启用额外规则。
