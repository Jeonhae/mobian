# Design

## Context

`ResultCard` 使用 `QGroupBox` + 一组事实标签；`WordResultCard` 也是 `QGroupBox`，但内部只有裸值标签和一个 `DefinitionView(QPlainTextEdit)`。两者没有共享布局参数，释义视图还保留编辑框边框/默认背景，因此视觉风格分裂。

## Goals / Non-Goals

**Goals:**

- 词语卡和单字/逐字卡使用同一套卡片外壳、margins、spacing、字体和背景。
- 词语卡增加“词语 / 拼音 / 释义 / 来源”标签。
- 释义只读、无边框、透明背景，长内容内部滚动。
- 保持词语卡置顶、只读、不可收藏、不写入 TSV。

**Non-Goals:**

- 不改变词语数据、查询、逐字卡内容或收藏。
- 不把词语卡改成 `ResultCard`/`LookupItem` 模型。
- 不引入全局 stylesheet 覆盖所有 Qt 控件。

## Decisions

### 1. 共享卡片布局函数

在 `result_panel.py` 增加一个小的共享布局/样式函数：

```text
make_card_layout(group_box) -> QVBoxLayout
  contentsMargins: 12
  spacing: 8
```

`ResultCard` 和 `WordResultCard` 都通过它创建布局。这样卡片外壳的间距一致，不依赖两个类各自默认值。

### 2. 词语卡使用“标签 + 值”行

`WordResultCard` 改为：

```text
词语
<word>

拼音
<pinyin>

释义
<definition view>

来源
<source>
```

标签使用与单字事实区相同的 `QLabel` 视觉；值使用同样的字体/边距。来源行使用固定“来源”标签，值只显示来源/版本/许可证，不再重复 `来源：` 前缀。

### 3. 释义视图去掉编辑器外观

`DefinitionView` 保留只读和内部滚动，但：

- `setFrameShape(QFrame.Shape.NoFrame)`
- 背景透明/与卡片一致
- 不显示焦点边框或编辑器高亮
- 高度仍受上限约束

这样长释义可滚动，但视觉上不再像一个独立的输入框。

### 4. 背景统一

不新增全局 stylesheet；使用同一 `QGroupBox` 和 palette。卡片背景由 `ResultPanel`/父窗口统一提供，子控件不再用 `QPlainTextEdit` 的默认 Base 背景覆盖。若需要显式设置，只设置透明背景，不设置单独颜色。

### 5. 保持行为不变

- 词语卡仍在逐字卡上方。
- 收藏按钮仍不存在。
- `ResultCard` 的字段/事实/收藏行为不变。
- 词语卡状态切换仍由 `WordStatus` 控制。

## Risks / Trade-offs

- **修改 `ResultCard` 布局影响现有卡片间距** → 共享 helper 只设置 margins/spacing，并跑现有 UI 测试；必要时只对卡片容器应用，不碰字段控件。
- **透明 QPlainTextEdit 在深色主题下文字对比不足** → 使用父级 palette 的 Text 颜色，测试背景/文字可见性。
- **长释义仍撑高卡片** → 保持 `DefinitionView` 的高度上限和内部滚动。
- **来源/标签行变长** → 自动换行，不横向滚动。

## Migration Plan

1. 抽共享卡片布局 helper。
2. 重构 `WordResultCard` 标签结构。
3. 调整 `DefinitionView` 边框/背景。
4. 更新 `ResultCard` 使用共享布局。
5. 补 UI 测试和 README（如需要）。

## Open Questions

无。
