# Tasks

## 1. 部分字段数据模型

- [ ] 1.1 为 `DictionaryEntry` 写测试：readings 必需；definitions 可为空；提供 `has_definitions`；多字符/空读音仍拒绝；运行 `uv run pytest tests/core/test_dictionary.py -q` 确认先失败
- [ ] 1.2 修改 `DictionaryEntry` 校验和 `UnihanDictionary` 加载逻辑，允许空 definitions，坏记录仍跳过；运行 `uv run pytest tests/core/test_dictionary.py tests/infra/test_unihan.py -q` 通过
- [ ] 1.3 更新数据/loader 测试夹具，覆盖“有读音无定义”和“有定义无读音不收录”的边界；运行字典测试通过

## 2. 扩大 Unihan 数据覆盖

- [ ] 2.1 修改 `scripts/build_unihan_data.py`：kMandarin 必需，kDefinition 可选；只有定义的记录跳过；写 fixture 测试断言 reading-only 收录、definitions-only 跳过；运行构建脚本测试通过
- [ ] 2.2 用 Unicode 18.0.0 重新生成 `src/mobian/data/unihan.json.gz`，更新 `src/mobian/data/README.md` 的条数/策略/跳过数；运行真实数据测试，断言 `U+20003` 有读音无定义、`㺷` 有读音+定义
- [ ] 2.3 更新数据来源/许可证说明（Unicode License V3）和覆盖率数字；验证数据仍能通过 `UnihanDictionary` 加载，提交新数据

## 3. 事实与解释分开建模

- [ ] 3.1 为 `LookupItem` 增加 `authoritative: DictionaryEntry | None` 和 `explanation: RareCharEntry | None`；更新服务测试断言本地/字库/模型三种路径字段分离，运行先失败
- [ ] 3.2 修改 `lookup_confirmed`/`relookup_item`：字库命中保存 facts+explanation，模型失败保留 facts；字库未命中只填 explanation；运行 `uv run pytest tests/services/test_lookup_service.py -q` 通过
- [ ] 3.3 修改 `merge_dictionary_explanation` 支持空 definitions；无字库释义且无模型释义时 meanings 为空；增加“只有读音”的模型成功/失败测试
- [ ] 3.4 保持 `entry` 最终行兼容 TSV，验证保存得到一行合法 TSV，且读音来自字库；运行服务测试通过

## 4. 事实/解释完整拆分 UI

- [ ] 4.1 为 `ResultCard` 写失败测试：字库命中时显示只读事实区；模型解释区可编辑；事实区没有可编辑字/拼音字段；运行 `uv run pytest tests/ui/test_result_panel.py -q` 先失败
- [ ] 4.2 实现事实区只读、模型解释区可编辑和“字库未提供释义”展示；运行 UI 测试通过
- [ ] 4.3 增加独立“修正识别字”输入和按字重查测试；验证 facts 路径 `set_edited_char`/`request_relookup` 使用该输入，local/model-only 保持旧行为
- [ ] 4.4 实现 `ResultCard.edited_row()`：facts 路径用事实 char/readings + 可编辑解释字段生成 8 列；local/model-only 沿用旧字段；测试保存 TSV 行
- [ ] 4.5 验证事实/解释并存、只有读音、模型未命中、本地记录、长字段编辑/保存均不回归；运行 `uv run pytest tests/ui/test_result_panel.py tests/ui/test_main_window.py -q` 通过

## 5. 集成、文档与门禁

- [ ] 5.1 增加集成测试：`U+20003` 真实 Unihan 数据 + fake 模型解释，断言事实区有读音、释义缺失、来源/警告正确；运行 `uv run pytest tests/integration -q` 通过
- [ ] 5.2 更新 README：覆盖率提升、部分字段行为、事实/解释分区、模型失败保留读音、仅定义记录暂不覆盖；核对界面文案
- [ ] 5.3 确认 PyInstaller `--collect-data mobian` 仍收集新数据文件；构建 exe 并查询 `U+20003`/`㺷`，记录事实区/模型区结果
- [ ] 5.4 运行完整门禁 `uv run pytest`、`uv run ruff check .`、`uv run mypy src`，确认全部通过

## Workflow follow-up

- 评审通过后归档该变更，并确认 `openspec/specs/authoritative-character-data/spec.md` 与 `openspec/specs/character-lookup/spec.md` 已包含部分字段和事实/解释分离要求。
