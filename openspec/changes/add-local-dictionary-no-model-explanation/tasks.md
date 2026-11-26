# Tasks

## 1. 本地字库数据导入

- [ ] 1.1 新增 `scripts/build_chinese_dictionary_data.py`，解析 `char_base.json`/`char_detail.json` 的 JSONL 变体，输出规范 gzip JSON；用转换测试验证多音字、行尾逗号、空 content、simplified-only 和无效字符处理。
- [ ] 1.2 用本地 `C:\Users\Jeonhae\Downloads\chinese-dictionary` 生成 `src/mobian/data/chinese_dictionary.json.gz`，包含来源、版本、MIT 许可证和生成时间；验证约 21,000 条，确认未包含 `word.json`/`idiom.json`。
- [ ] 1.3 添加 `src/mobian/data/LICENSE-chinese-dictionary.txt` 和数据 README 来源说明；验证 PyInstaller `--collect-data mobian` 能找到新数据文件和许可证。

## 2. 多源字库核心

- [ ] 2.1 扩展 `DictionaryEntry`：增加释义来源、释义版本、释义许可证、释义语言和主来源许可证字段；用 core 测试验证默认值、不可变性和既有字段兼容。
- [ ] 2.2 扩展规范字库加载逻辑读取 meta 中的来源、版本和许可证，并填入每个 entry；用 loader 测试验证 Unihan 与中文字典两份数据均能加载。
- [ ] 2.3 新增 `DictionaryRegistry`，实现显式字段策略：Unihan 优先读音/笔画/结构，中文字典优先中文释义，Unihan 英文释义兜底，单源失败隔离；用 registry 测试覆盖混合来源、仅中文字典、仅 Unihan、英文兜底、两源缺失和单源损坏。

## 3. 释义服务去模型化

- [ ] 3.1 修改 `LookupService.lookup_confirmed`：字库命中直接生成本地结果，不调用 `_explain_authoritative`；字库未命中返回“本地字库未收录”，不调用 `_lookup_model` 作为释义回退。
- [ ] 3.2 修改 `relookup` 和 `relookup_item` 的字库路径，保持本地生词本优先、词典重查和用户修正字行为，但不再调用模型解释。
- [ ] 3.3 增加服务测试证明字库命中、字库未命中、模型客户端抛错、模型未配置时都不会发起释义模型请求；验证多字 `lookup_confirmed` 路径继承相同行为。

## 4. 结果展示与保存

- [ ] 4.1 修改 `ResultPanel`：字库事实区区分 Unihan、汉语拼音辞典、Unihan 英文兜底和缺失释义；来源区显示实际使用源的版本与许可证。
- [ ] 4.2 修改字库结果的保存行组合：没有模型解释字段时，用字库读音和释义生成 TSV 的拼音/现代义项，避免空释义覆盖；用 UI 测试验证保存结果。
- [ ] 4.3 清理结果卡中已不可能出现的 `authoritative+model`/模型解释分支，保留本地未收录、重查和失败处理；用 UI 测试覆盖字库-only 卡片和保存。

## 5. 接线、文档与门禁

- [ ] 5.1 把 `app.py` 的单 `UnihanDictionary` 替换为 Unihan + 中文字典 registry，并把单源加载失败提示接入启动状态；用应用/窗口测试验证字库可用性提示。
- [ ] 5.2 更新 README 和数据说明：记录中文字典来源、版本、MIT 许可证、字段策略、英文兜底和生成命令；按文档命令重新生成数据并验证可复现。
- [ ] 5.3 跑全量 `pytest`、`ruff check .`、`mypy src`；构建 exe，验证 Unihan + 中文字典数据均被收集，字库-only 结果不触发模型解释调用。

## Workflow follow-up

- 评审通过后归档该 change，并确认主 specs 已按 delta 更新。
- 本 change 不改变识别阶段模型使用；后续可单独提出“识别去模型化”变更。
