# Unify Results Scroll Area Design

**Date:** 2026-11-29

**Status:** Approved for planning

## Context

`ResultPanel` 目前把 `WordResultCard` 放在面板 `_layout` 中，把逐字卡放进 `_scroll`。因此结果区有两个垂直滚动入口：外层结果滚动条和词语释义 `DefinitionView` 的内部滚动条。

OpenSpec change: `openspec/changes/unify-results-scroll-area/`.

## Goals

- 词语卡与逐字卡位于同一个 `QScrollArea`。
- 结果区只保留一个垂直滚动条。
- 词语释义按内容展开，不再内部滚动。
- 词语卡位于逐字卡上方，随结果一起滚动。
- 词语卡更新不自动改变滚动位置。
- group index 绑定和逐字卡行为不变。

## Non-Goals

- 不实现 sticky 词语卡。
- 不改变词语查询、逐字查询、收藏、TSV 或卡片字段内容。
- 不改变候选项、识别或数据层。
- 不引入新的滚动同步机制。

## Architecture

```text
ResultPanel
  QVBoxLayout (_layout)
    QScrollArea (_scroll)
      QWidget (_container)
        QVBoxLayout (_content_layout)
          WordResultCard (word_card)
          QVBoxLayout (_cards_layout)
            ResultCard / PlaceholderCard...
```

`_cards_layout` 只包含逐字/占位卡；词语卡不在 `_cards` 列表中。这样 group index、`item_at(index)` 和卡片替换逻辑保持不变。

## Decisions

### 1. 词语卡移入滚动容器

- 从 `ResultPanel._layout` 移除 `word_card`。
- 在 `_container` 的 `_content_layout` 中加入 `word_card`，位于 `_cards_layout` 之前。
- `word_card.hide()` 时布局自然塌陷，逐字卡从顶部开始。
- `_scroll` 是唯一垂直滚动区域。

### 2. 词语释义改为只读自动高度文本

`WordResultCard` 的释义从 `DefinitionView` 改为可选择的只读 `QLabel`：

```text
setWordWrap(True)
setTextInteractionFlags(TextSelectableByMouse | TextSelectableByKeyboard)
setFocusPolicy(StrongFocus)
```

- 高度随文本内容展开。
- 没有内部 `QScrollArea`/滚动条。
- 长释义由外层结果区统一滚动。
- 原有标题、标签、来源、只读和无收藏行为不变。

如果 `DefinitionView` 没有其他使用者，删除它；否则只移除词语卡对它的使用。

### 3. 不自动滚动

- 词语卡从隐藏变为 READY/NOT_FOUND、或更新内容时，不调用 `ensureWidgetVisible`/`setValue`。
- 保持用户当前滚动位置。
- 词语卡在视野外时由用户自行滚回顶部。

### 4. 词语卡与逐字卡顺序

- `word_card` 始终是 `_content_layout` 的第一个 widget。
- 逐字卡顺序仍由 `_cards_layout` 内的 group index 决定。
- 词语卡显示/隐藏不重建逐字卡，不影响收藏/重试。

### 5. 长内容与高度

- 词语卡按释义内容自然变高。
- 结果区总高度超过视口时由 `_scroll` 提供滚动。
- 不设置词语卡内部高度上限。
- 逐字卡仍按现有方式显示，不改变字段滚动。

## Risks / Trade-offs

- **长词语释义使结果区很长** → 外层滚动承载；这是预期行为。
- **词语卡滚出视野** → 已接受；不实现 sticky。
- **词语卡更新时布局变化可能影响滚动位置** → 不主动设置滚动位置；只在测试中验证不跳动。
- **QLabel 长文本选择/焦点** → 只读可选择，允许复制；不引入输入控件。
- **`_cards_layout` 嵌套导致旧测试索引失效** → 更新测试使用 `_content_layout`/`_cards_layout`，不依赖旧 `_layout` 顺序。

## Migration Plan

1. 调整 `ResultPanel` 容器布局，把词语卡移入滚动容器。
2. 替换词语释义控件，移除内部滚动。
3. 更新滚动、顺序、长释义测试。
4. 更新 README（如需要）说明一个滚动条和词语卡随结果滚动。
5. 回滚：恢复词语卡到 `_layout` 和 `DefinitionView`。

## Open Questions

无。
