# Refine Candidate Panel Spacing Design

**Date:** 2026-12-05

**Status:** Proposed

**OpenSpec change:** `openspec/changes/refine-candidate-panel-spacing/`

## Context

当前 `TextCandidateGroupWidget` 把三个候选槽和手动输入行放在同一个顶层垂直布局里。候选槽布局和顶层布局都使用 Qt 默认的 6 px 间距，因此第三个槽到手动输入行的距离与槽与槽之间的距离完全相同。

结果是：候选槽像一个紧凑列表，手动输入却看起来像“第四个槽”，缺少“识别结果”与“手动补充”之间的段落层次。用户已确认选择纯留白方案，不增加分隔线或“或”标记。

实测约束（900×760，offscreen）：

- 当前面板高度：160 px
- 当前画布高度：504 px
- `MIN_HEIGHT = 80`，`MAX_HEIGHT = 260`
- 面板在 IDLE / RECOGNIZING / READY / FAILED 下保持固定高度

## Goals / Non-Goals

**Goals:**

- 通过接近性让手动输入读成独立段落，而不是第四个候选槽。
- 槽与槽之间保持 6 px 紧凑间距。
- 第三个槽与手动输入之间形成约 16 px 的可见段落间距。
- 间距在所有面板状态下恒定，继续保持固定高度。
- 保持 760 px 窗口下画布不低于 400 px、面板不超过 260 px。

**Non-Goals:**

- 不增加分隔线、文字标记或新控件。
- 不改变字体、颜色、控件样式或候选槽外观。
- 不改变查询路由、状态机、候选上限或手动输入行为。
- 不新增 spec delta；这是纯视觉调整，OpenSpec change 使用 `skip_specs: true`。

## Decisions

### 1. 纯留白，目标可见间距 16 px

第三个槽与手动输入之间的最终可见间距目标为 16 px。验收允许在渲染后按视觉效果在 16–20 px 之间微调；如果 16 px 仍显得太挤，将容器 top margin 调整为 20 px，并同步更新本设计和测试范围。

不采用分隔线：它会引入更强的表单分区感，并与当前深色紧凑界面产生额外的主题耦合。不采用“或”标记：语义更明确，但增加文字噪音。

### 2. 手动输入行使用独立透明容器

把“都不是，手动输入一个字或词：”标签、输入框和查询按钮放进一个透明的 `QWidget` 容器，容器使用水平布局，内容边距为 top=16、left/right/bottom=0。

结构如下：

```text
TextCandidateGroupWidget
  QVBoxLayout (spacing = 0)
    candidate_layout (spacing = 6)
      slot 0
      slot 1
      slot 2
    manual_section (transparent QWidget, top margin = 16)
      QHBoxLayout
        label "都不是，手动输入一个字或词："
        manual_input
        manual_button
```

- 顶层布局显式 `spacing = 0`，避免 Qt 默认间距叠加到段落间隔上。
- 候选槽布局显式 `spacing = 6`，锁定槽间距。
- 手动输入容器的 top margin 为 16 px，因此最终可见间距就是 16 px。
- 容器透明、无边框、无焦点策略变化；不改变输入和按钮行为。

这个结构避免直接改顶层 `spacing`。探索时发现，把顶层 `setSpacing(16)` 会把嵌套候选布局的间距也拉大，面板增加约 30 px，而不是预期的 16 px。独立容器把间距影响限制在“候选组 → 手动输入”这一处。

### 3. 间距状态恒定

间距是持久组结构的一部分，不随候选数量或面板状态变化。IDLE、RECOGNIZING、READY、空候选和 FAILED 都使用同一个容器和同一个 top margin。

不采用“有候选时才显示间距”的方案：那会让面板高度在状态之间跳动，破坏固定高度约束。

### 4. 用最终几何间距验收

自动化测试不只检查容器 margin，而是检查最终视觉结果：

- show 面板并处理布局事件后，把第三个槽和手动输入映射到同一坐标空间。
- 测量第三个槽底部到手动输入顶部的实际距离，断言落在 16–20 px。
- 同时测量槽与槽之间的实际距离，断言仍为 6 px。
- 保留现有固定高度测试，确保所有状态高度一致。

容器 margin 会与布局 spacing 叠加，所以只断言 margin 不能证明最终视觉间距。几何测量直接对应需求。

### 5. 不做 spec delta

本 change 不改变可观察的行为契约，只改变视觉间距。OpenSpec change 已设置 `skip_specs: true`；proposal、design、tasks 已记录范围。归档时不需要同步主规格。

## Data Flow / State Behavior

没有数据流变化。候选填充、候选点击、手动输入提交和状态切换逻辑保持不变。

视觉上的唯一变化是面板内容高度增加约 16 px：

- 面板仍然按 `sizeHint` 计算固定高度。
- 所有状态使用同一间距，因此状态切换时高度仍然稳定。
- 760 px 窗口下画布预计仍在 474–488 px 左右，高于 400 px 下限。
- 面板高度仍低于 260 px 上限。

## Testing

### Unit / widget tests

在 `tests/ui/test_candidate_panel.py` 增加或扩展测试：

- 启动后 show 面板，处理布局事件。
- 断言第三个槽底部到手动输入顶部的实际间距在 16–20 px。
- 断言槽与槽之间的实际间距为 6 px。
- 保留 `test_panel_height_is_stable_across_states`，确保 IDLE、RECOGNIZING、READY、FAILED 的高度一致，并继续断言高度在 `MIN_HEIGHT..MAX_HEIGHT` 内。

### Integration tests

`tests/integration/test_candidate_panel_lifecycle.py` 现有测试继续作为集成门禁：

- 760 px 窗口下画布高度 >= 400 px。
- 面板高度 <= 260 px。
- 启动、清空、识别中、就绪、失败的三槽和手动输入状态不变。

### Full gate

```powershell
uv run --no-sync pytest -o addopts="" -q
uv run --no-sync ruff check .
uv run --no-sync mypy src
git diff --check
openspec validate --all --strict
```

### Visual verification

- 以 100% 缩放渲染或启动应用，检查第三个槽与手动输入之间的留白是否明显大于槽间距。
- 检查 IDLE、READY、FAILED、清空后的间距和面板高度一致。
- 如果 16 px 仍太挤，调整到 20 px，并同步更新本设计和测试的上界。

## Risks / Trade-offs

- **[16 px 在深色主题下仍可能显得不够]** → 用渲染截图或启动 exe 验证；必要时调到 20 px，仍低于 `MAX_HEIGHT`。
- **[顶层 spacing 处理不当会误伤槽间距]** → 顶层显式 `spacing = 0`，候选布局显式 `spacing = 6`，并用几何测试锁定两者。
- **[容器 margin 与布局 spacing 叠加]** → 以最终几何距离验收，而不是只测 margin。
- **[面板增高挤压画布]** → 现有 760 px / 400 px 集成测试继续运行；探索测量显示仍有约 88 px 余量。
- **[几何测试对布局时机敏感]** → show 后显式处理事件，必要时使用 `qtbot.waitUntil` 等待几何稳定；避免依赖固定窗口尺寸以外的环境细节。

## Migration Plan

无数据、配置或 API 迁移。该改动是纯视觉调整；回滚方式是移除手动输入容器或将其 top margin 恢复为 0。

## Open Questions

无。间距目标、实现层级、状态恒定性和测试方式均已确认。
