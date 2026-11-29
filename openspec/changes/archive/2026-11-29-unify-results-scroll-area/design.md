# Design

## Context

`ResultPanel` 目前把 `WordResultCard` 直接放在面板 `_layout` 中，再把逐字卡放进 `_scroll`。词语卡位于结果滚动区外，因此有两个垂直滚动区域：结果区滚动条和词语释义 `DefinitionView` 的内部滚动条。

## Goals / Non-Goals

**Goals:**

- 词语卡和逐字卡位于同一个 `QScrollArea`。
- 结果区只有一个垂直滚动条。
- 词语释义不再内部滚动，长内容由外层结果区滚动。
- 词语卡隐藏时逐字卡仍从顶部开始；group index 绑定不变。

**Non-Goals:**

- 不改变词语查询、逐字查询、收藏、TSV 或卡片内容。
- 不实现 sticky 词语卡。
- 不改变候选项或其他页面。

## Decisions

### 1. 结果内容使用嵌套布局

`ResultPanel` 结构改为：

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

- `word_card` 从 `_layout` 移到 `_content_layout`。
- `_cards_layout` 只包含逐字/占位卡，因此 group index 不受词语卡影响。
- 词语卡隐藏时，布局自然折叠，逐字卡从顶部开始。
- `_scroll` 仍是唯一垂直滚动容器。

### 2. 词语释义改为无内部滚动的只读文本

`WordResultCard` 的释义从 `DefinitionView` 改为可选择的只读 `QLabel`：

```text
setWordWrap(True)
setTextInteractionFlags(TextSelectableByMouse | TextSelectableByKeyboard)
setFocusPolicy(StrongFocus)
```

- 内容按宽度换行。
- 高度随文本增长。
- 不再有 `QPlainTextEdit` 边框、内部滚动条或固定最大高度。
- 长释义由外层 `_scroll` 承载。

`DefinitionView` 若没有其他使用者则删除；测试改为验证释义没有内部滚动控件。

### 3. 词语卡与逐字卡的顺序

- 词语卡始终位于 `_content_layout` 的第一个 widget。
- 逐字卡仍在 `_cards_layout` 中按 group index 排列。
- 词语卡显示/隐藏不改变 `_cards` 列表或 `item_at(index)`。
- 结果区只有一个 scroll bar。

### 4. 滚动行为

- 用户滚动结果区时，词语卡和逐字卡一起移动。
- 不实现词语卡 sticky；这是用户确认的取舍。
- 词语卡更新（PENDING/READY/NOT_FOUND）只替换卡片内容，不改滚动位置或 `_cards_layout`。

## Risks / Trade-offs

- **长词语释义使结果区很长** → 由外层滚动承载，这是目标行为。
- **词语卡滚出视野** → 已接受；若未来需要 sticky，另行设计滚动同步。
- **`_content_layout`/`_cards_layout` 嵌套导致测试索引变化** → 测试使用 `_content_layout.indexOf` 和 `_cards_layout`，不依赖旧 `_layout` 顺序。
- **QLabel 长文本选择/焦点** → 只读可选择，允许复制；不引入输入控件。
- **空词语卡隐藏后留空** → 隐藏 widget 自然塌陷；测试逐字卡从顶部开始。

## Migration Plan

1. 重构 `ResultPanel` 容器布局。
2. 把 `word_card` 移入滚动容器。
3. 将词语释义改为只读 QLabel，移除内部滚动。
4. 更新顺序/滚动/长释义测试。
5. 回滚：恢复 word card 到 `_layout` 和 DefinitionView。

## Open Questions

无。
