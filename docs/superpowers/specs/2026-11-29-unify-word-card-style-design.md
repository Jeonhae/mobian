# Unify Word Card Style Design

**Date:** 2026-11-29

**Status:** Approved for planning

## Context

`ResultCard` 使用 `QGroupBox` 和一组“字段标签 + 值”；`WordResultCard` 也是 `QGroupBox`，但内部只有裸值和一个 `DefinitionView(QPlainTextEdit)`。两者没有共享布局参数，释义视图还保留编辑框边框/默认背景，导致词语卡看起来像另一种组件。

OpenSpec change: `openspec/changes/unify-word-card-style/`.

## Goals

- 词语卡与单字/逐字结果卡使用同一套卡片外壳、margins、spacing、字体和背景。
- 词语卡标题改为“词语结果”，内部显示“词语 / 拼音 / 释义 / 来源”标签及值。
- 释义视图只读、无边框、透明背景，保留内部滚动和高度上限。
- 保持词语卡置顶、只读、不可收藏、不写入 TSV。

## Non-Goals

- 不改变词语数据、查询、逐字结果或收藏行为。
- 不把词语卡做成 `ResultCard`/`LookupItem`。
- 不新增全局 stylesheet。
- 不改变候选项或结果卡字段内容。

## Architecture

```text
ResultPanel
  WordResultCard(QGroupBox("词语结果"))
    label 词语   + value
    label 拼音   + value
    label 释义   + DefinitionView
    label 来源   + value

  ResultCard(QGroupBox("结果 N"))
    label 字     + value
    label 拼音   + value
    label 字库释义 + value
    ...
```

## Decisions

### 1. 共享卡片布局

在 `result_panel.py` 增加小型共享布局 helper：

```text
make_card_layout(group_box) -> QVBoxLayout
  contentsMargins: 12
  spacing: 8
```

`ResultCard` 和 `WordResultCard` 都使用它。只统一卡片布局参数，不改字段控件的业务行为。

### 2. 词语卡使用完整标签结构

标题：

```text
QGroupBox("词语结果")
```

内部按顺序：

```text
QLabel("词语") + QLabel(word)
QLabel("拼音") + QLabel(pinyin)
QLabel("释义") + DefinitionView(definitions)
QLabel("来源") + QLabel(source)
```

值使用与单字卡相同的字体/换行行为。来源不再单独用 `来源：...` 的混合标签，而是固定标签 + 值。

### 3. 释义视图去编辑器外观

`DefinitionView` 保留：

- `setReadOnly(True)`
- 内部垂直滚动
- 高度上限

移除/调整：

- `setFrameShape(QFrame.Shape.NoFrame)`
- 背景透明，跟随卡片 palette
- 不显示编辑框焦点边框
- 文本颜色使用父级 palette 的文本颜色

### 4. 背景一致

不新增全局 stylesheet。使用同一个 `QGroupBox` 和父级 palette；词语卡和逐字卡不各自设置背景色。若必须显式设置，只设置透明背景，不引入第二种颜色。

### 5. 行为不变

- 词语卡仍在逐字卡上方。
- 词语状态仍为 WAITING/PENDING/READY/NOT_FOUND/ERROR。
- 词语卡无收藏星标、无 TSV 写入口。
- 逐字卡字段、收藏、错误重试不变。

## Risks / Trade-offs

- **共享布局改变逐字卡间距** → 只统一 margins/spacing，并跑现有结果卡测试；有回归时只调整 helper。
- **深色主题下透明文本对比不足** → 使用父级 palette 文本色，做 offscreen 可见性/样式测试。
- **长释义撑高卡片** → 保持 `DefinitionView` 最大高度和内部滚动。
- **标签重复** → 组标题使用“词语结果”，内部字段使用“词语”，避免“词语/词语”重复。

## Testing

```text
- 词语卡标题为“词语结果”
- 标签顺序：词语、拼音、释义、来源
- 每个标签和值正确显示
- 词语卡与逐字卡使用相同 margins/spacing
- DefinitionView 只读、无边框、透明背景
- 长释义内部滚动且卡片高度受控
- 词语卡无收藏按钮/TSV 入口
- 逐字卡现有测试全部通过
```

## Migration Plan

1. 增加共享卡片布局 helper。
2. 重构 `WordResultCard` 标签结构。
3. 调整 `DefinitionView` 边框/背景。
4. 让 `ResultCard` 使用共享布局。
5. 补 UI 测试和 README（如需要）。

## Open Questions

无。
