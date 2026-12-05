# Proposal

## Why

当前三个候选槽之间的间距与第三个槽到手动输入行之间的间距相同（都是 6 px），导致手动输入看起来像“第四个候选槽”，缺少“候选结果”和“手动补充”之间的段落层次。用户已确认选择纯留白方案，不增加分隔线。

## What Changes

- 保持三个候选槽之间的 6 px 间距不变。
- 在第三个候选槽与手动输入行之间增加固定 20 px 段落间距。
- 不新增分隔线、文字标记或控件。
- 间距在空闲、识别中、就绪、空候选和失败状态保持恒定，继续满足固定面板高度和 760 px 窗口下画布不低于 400 px 的约束。
- 这是纯视觉调整，不改变查询路由、候选上限、状态机或手动输入行为。

## Capabilities

### New Capabilities

- 无。

### Modified Capabilities

- 无。本次没有 spec-level 行为变化；该 change 将设置 `skip_specs: true`，不做 delta spec 同步。

## Impact

- `src/mobian/ui/candidate_panel.py` 中 `TextCandidateGroupWidget` 的垂直布局。
- 可能补充 `tests/ui/test_candidate_panel.py` 或 `tests/integration/test_candidate_panel_lifecycle.py` 的固定高度/布局回归断言。
- 不涉及 API、依赖、数据、查询路由、Windows Ink、字库、生词本、设置或打包参数。
