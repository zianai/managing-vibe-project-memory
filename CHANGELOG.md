# 变更记录

这里按发布版本记录使用者和维护者需要了解的变化。下列三个已发布版本均使用协议 3.0、schema 3。发布版本与记录格式分别管理。

## Unreleased

- 更新 README 与字段参考，说明命令用法、机械检查范围和人工判断边界（[#12](https://github.com/zianai/managing-vibe-project-memory/pull/12)）。
- 加强归档、主体绑定、完成判定及相关回归检查（[#13](https://github.com/zianai/managing-vibe-project-memory/pull/13)）。
- 对齐字段说明和检查行为，补充评审模式、授权依据校验，以及未识别风险原因等提示（[#14](https://github.com/zianai/managing-vibe-project-memory/pull/14)）。
- 归档会保留历史记录中的有效引用。若全检出现新增错误，归档会回滚。成功时显示复查后的实际错误数（[#15](https://github.com/zianai/managing-vibe-project-memory/pull/15)）。
- 整理连续性研究、确定性 Memory Eval 和 CI 检查，补充[贡献与手工发布流程](CONTRIBUTING.md)（[#16](https://github.com/zianai/managing-vibe-project-memory/pull/16)）。
- 初始化和归档会检查所有活动任务的保护范围。归档前用临时索引核对目标文件清单。来源含未跟踪文件、目标会漏掉文件或无法核实保护范围时，操作会停止。
- 修复大小写别名下的路径保护和归档，兼容 Git 对 Unicode 文件名的预组合。归档会识别子模块边界及稀疏检出隐藏的忽略规则。工作树声明须逐个覆盖文件，引用独立嵌套仓库时请在该仓库内重新生成声明。
- 旧记录请先运行 `check --full`。任务开关须使用未加引号的 `true` 或 `false`，保护路径须为字符串列表。当前 Git 声明按项目相对路径逐个核对。遇到类型错误或路径匹配变化时，请确认原意并重新验证，检查器不会改写记录。详见[字段参考](references/field-reference.md)。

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
