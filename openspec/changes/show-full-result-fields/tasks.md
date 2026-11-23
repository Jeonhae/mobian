# Tasks

## 1. 长字段多行控件

- [ ] 1.1 为结果卡片写失败测试：`同音字`/`现代义项`/`文言语境例句`/`异体通假` 使用可换行多行控件，长文本完整保留；`字`/`拼音`/`专名读音`/`更新时间` 仍是单行；验证 `uv run pytest tests/ui/test_result_panel.py -q` 先失败
- [ ] 1.2 实现多行字段控件（按宽度换行、关闭水平滚动、最小/最大高度、内容变化自动调整）并接入 `ResultCard`；验证 `uv run pytest tests/ui/test_result_panel.py -q` 通过

## 2. 编辑取值与布局

- [ ] 2.1 为 `edited_rows()` 写失败测试：长字段编辑后的完整文本进入保存行；本地行与模型结果都适用；验证先失败
- [ ] 2.2 让 `edited_rows()` 对多行控件用完整文本取值，并对结果区关闭水平滚动、保持纵向滚动；验证 `uv run pytest tests/ui/test_result_panel.py -q` 通过

## 3. 多字与回归

- [ ] 3.1 为多字结果写测试：多个卡片各自完整展示长字段，结果区可纵向滚动，横向不溢出；本地/模型来源标签不受影响；验证先失败
- [ ] 3.2 调整布局与测试 helper，确认多字结果和既有编辑/保存/重查行为不回归；验证 `uv run pytest tests/ui/test_result_panel.py tests/ui/test_main_window.py -q` 通过

## 4. 质量门禁

- [ ] 4.1 运行完整门禁 `uv run pytest`、`uv run ruff check .`、`uv run mypy src`，验证全部无错误

## Workflow follow-up

- 评审通过后归档该变更，并确认 `openspec/specs/character-lookup/spec.md` 已包含完整显示与编辑保存要求。
