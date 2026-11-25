# Tasks

## 1. 字典数据契约与加载器

- [x] 1.1 新建 `src/mobian/core/dictionary.py`，定义 `DictionaryEntry`（char、readings、definitions、total_strokes、radical_stroke、source、source_version）和 `AuthoritativeDictionary.lookup(char) -> DictionaryEntry | None`；写测试断言字段和不可变性，运行 `uv run pytest tests/core/test_dictionary.py -q` 通过
- [x] 1.2 新建 `src/mobian/infra/unihan.py` 的 `UnihanDictionary`，支持注入数据路径、`importlib.resources` 默认加载和按字符查询；用测试 fixture 断言命中、未命中和字段映射，运行对应测试通过
- [x] 1.3 增加数据文件缺失/损坏/非法字符的失败测试，确认字典返回不可用或 None、不抛未处理异常；运行 `uv run pytest tests/infra/test_unihan.py -q` 通过

## 2. Unihan 数据构建与版本元数据

- [x] 2.1 新建 `scripts/build_unihan_data.py`：从官方 `Unihan.zip` 读取 `Unihan_Readings.txt` 和 `Unihan_IRGSources.txt`，生成压缩 JSON，包含字符、码位、读音、定义、笔画、部首、来源、版本和许可证；用一个小型 fixture zip 验证输出结构和版本字段
- [x] 2.2 生成并提交 `src/mobian/data/unihan.json.gz` 及数据来源/版本/许可证说明；增加数据回归测试，断言 `㺷` 的读音包含 `xù`、定义关联“珬/玉(jade)”，运行测试通过
- [x] 2.3 在数据类型/加载器中记录 `source_version`，并验证缺失字段、空读音、无定义的字不会生成伪造事实；运行字典测试通过

## 3. 受约束的模型解释

- [x] 3.1 在 `LLMClient` 增加 `explain_text(char: str, facts: str) -> str`，提示词包含字库读音、定义、结构和“只能依据字库事实解释、不得新增/改写读音”的约束；写测试断言请求包含字符和字库事实，运行 `uv run pytest tests/infra/test_llm_client.py -q` 通过
- [x] 3.2 增加模型输出读音过滤/校验 helper：只保留字库允许的读音，冲突读音丢弃并生成 warning；写测试覆盖一致、冲突、模型新增读音三种情况
- [x] 3.3 增加模型解释失败（超时/解析失败）时仍可构造字库事实结果的测试；运行对应测试通过

## 4. 释义编排与来源

- [x] 4.1 为 `LookupService` 增加可选 `dictionary: AuthoritativeDictionary | None`，实现顺序：本地生词本完整记录 → 权威字库 → 模型；写测试覆盖本地优先、字库命中、字库未命中，运行 `uv run pytest tests/services/test_lookup_service.py -q` 通过
- [x] 4.2 实现字库事实注入模型、读音校验和最终 `RareCharEntry` 合并；测试断言冲突读音被替换为字库读音、模型解释保留、warning 可见
- [x] 4.3 测试模型解释失败时返回字库读音/基本释义、来源为“权威字库（未采用模型解释）”；字库未命中时来源为“模型解释（未校验）”；运行服务测试通过
- [x] 4.4 让 `relookup` 复用同一套字典/模型校验，并验证重查结果仍以用户修正字为准；运行服务测试通过
- [x] 4.5 在 `app.main` 构造并注入 `UnihanDictionary`，数据不可用时传 None 并记录 warning；写 app 测试确认注入和失败回退，运行 `uv run pytest tests/test_app.py -q` 通过

## 5. 来源 UI、文档、集成与打包

- [x] 5.1 扩展 `ResultPanel` 来源文案：`local`、`authoritative+model`、`authoritative`、`model-unverified`；写 UI 测试断言四种来源标签，运行 `uv run pytest tests/ui/test_result_panel.py -q` 通过
- [x] 5.2 增加 `㺷` 集成测试：真实 Unihan 数据 + fake 模型返回 `yù`，最终读音为 `xù`、保留“珬/玉”事实、warning 存在、来源正确；运行 `uv run pytest tests/integration/test_end_to_end.py -q` 通过
- [x] 5.3 更新 README：说明权威字库来源/版本、模型仅解释、冲突处理、未校验标记、数据更新脚本和许可证；核对文档与界面文案一致
- [x] 5.4 更新 PyInstaller 构建以收集 `mobian` 数据（如 `--collect-data mobian`），构建 exe，验证程序能找到数据并完成 `㺷` 查询；记录结果
- [x] 5.5 运行完整门禁 `uv run pytest`、`uv run ruff check .`、`uv run mypy src`，确认全部通过

## Workflow follow-up

- 评审通过后归档该变更，并确认 `openspec/specs/authoritative-character-data/spec.md` 与 `openspec/specs/character-lookup/spec.md` 已包含权威字库和未校验模型解释要求。
