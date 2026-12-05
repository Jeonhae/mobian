# Proposal

## Why

候选面板在启动和清空画布时只显示一句占位文字，没有候选槽，也没有手动输入；用户必须先手写一次才能使用手动输入。识别失败时也不显示手动输入，用户无法直接改用键盘输入。固定三槽和常驻手动输入可以让面板结构稳定，并让“手写或输入”从应用启动起就可用。

## What Changes

- 候选面板始终显示三个候选槽和一份整体手动输入。
- 空槽为禁用按钮，显示 `空槽`，悬停提示“暂无候选”。
- 启动/清空时三槽为空，手动输入可用；状态栏显示 `请手写或输入一个字或词进行查询`。
- 识别中三槽和手动输入禁用；状态栏显示识别进度。
- 有候选时依次填入 1–3 个，剩余槽保持为空；手动输入可用。
- 无候选时三槽为空，手动输入可用；状态栏显示 `无本地候选，请手动输入`。
- 识别失败时三槽为空，手动输入可用；状态栏显示“失败原因；请手动输入一个字或词”。
- 手写组件缺失时三槽为空，手动输入可用；状态栏显示组件缺失提示，并保留“安装手写组件”入口。
- 状态栏优先级：缺组件/字库警告优先于空闲提示。
- 候选面板高度保持稳定，避免启动、识别和失败之间反复伸缩。

## Capabilities

### New Capabilities

<!-- 无。 -->

### Modified Capabilities

- `character-lookup`: 候选面板从“启动/清空占位且无手动输入”改为固定三槽、常驻手动输入，并调整失败状态和状态栏提示。
- `handwriting-input`: 候选面板高度从“空闲占位随内容展开”改为固定三槽布局，并同步画布高度回归要求。

## Impact

- `src/mobian/ui/candidate_panel.py`: 固定三槽、空槽占位、手动输入常驻、状态映射。
- `src/mobian/ui/main_window.py`: 启动/清空状态栏提示、失败/缺组件状态栏后缀、手动输入可用性。
- `tests/ui/test_candidate_panel.py`、`tests/ui/test_main_window.py`、`tests/integration/test_candidate_panel_lifecycle.py`: 更新状态、高度、手动输入和候选数量断言。
- `openspec/specs/character-lookup/spec.md`、`openspec/specs/handwriting-input/spec.md`: 归档时同步。
- 不改变查询路由、Windows Ink 识别、字库、生词本、设置或打包参数。
