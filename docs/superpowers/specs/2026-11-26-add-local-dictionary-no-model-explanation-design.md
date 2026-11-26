# 本地字库与取消模型解释设计

日期：2026-11-26
状态：待确认
相关变更：`openspec/changes/add-local-dictionary-no-model-explanation/`

## Intent

当前字库命中后仍会自动调用大模型生成解释，字库未命中时还会回退模型，释义阶段无法脱离模型运行。本地 `mapull/chinese-dictionary`（汉语拼音辞典，MIT）可提供中文释义；本变更让释义阶段完全本地化。

**范围边界：** 识别阶段的单字自动模型补充、多字 VLM 回退和模型配置门禁保持不变。用户确认选择 A：没有模型配置时仍不能进入查询流程；本地字库在已配置模型、但释义阶段不调用模型的条件下工作。

## Goals

- 新增 `汉语拼音辞典` 本地字库源，随程序离线加载。
- 多源字库按字段解析：
  - Unihan 提供读音、总笔画、结构主事实。
  - 中文字典提供中文释义。
  - 中文缺失时用 Unihan 英文释义兜底。
  - 两者都缺失时明确显示缺失。
- 字库命中/未命中都不调用模型生成释义。
- 字库结果可以保存到现有 8 列 TSV，不因没有模型解释写空释义。
- 展示每个字段的来源、版本和许可证。

## Non-Goals

- 不改变识别阶段的模型使用。
- 不移除模型配置门禁。
- 不实现“无模型也能启动/识别”的完整本地模式。
- 不导入 `word.json`/`idiom.json`。
- 不实现任意用户目录的动态挂载。
- 不改变 TSV 列结构或生词本优先顺序。
- 不让中文字典拼音覆盖 Unihan 读音。

## Constraints

- 离线运行，不在运行时访问 GitHub。
- `chinese-dictionary` 是“一行一个 JSON 对象 + 行尾逗号”的 JSONL 变体，需构建时转换。
- MIT 许可证允许分发，但数据准确性有限，必须保留来源和许可证。
- 现有 `AuthoritativeDictionary` 协议尽量保持不变，避免影响查询编排。
- 识别模型客户端保留给识别阶段，不在释义路径调用。

## Approaches

1. **显式多源 registry + 字段策略（选用）**  
   `DictionaryRegistry` 分别取得 Unihan 和中文字典记录，再按字段组合。能保留 Unihan 读音，同时让中文字典补中文释义；来源可追溯。实现中等，测试面清晰。

2. **按优先级首命中**  
   第一个有记录的源直接返回。实现最简单，但中文字典只有 21,056 字，按 Unihan 优先会浪费中文释义；按中文字典优先则会丢掉大量 Unihan 独有字。

3. **多源并列展示**  
   同一个字显示多张字库卡。最透明，但 UI、保存和规格都明显变重，不适合作为第一版。

4. **一次性完全移除模型**  
   同时取消识别模型、配置门禁和模型客户端。超出本次范围，会把数据、识别和 UI 风险绑在一起。

选择 1。它把“释义去模型化”和“识别去模型化”分开，允许先验证本地字库质量和覆盖。

## Design

### 1. 本地数据导入

新增构建脚本，将本地 `chinese-dictionary` 转为：

```text
src/mobian/data/chinese_dictionary.json.gz
```

数据格式与现有 Unihan 归档同构：

```json
{
  "meta": {
    "source": "汉语拼音辞典",
    "source_version": "<导入版本>",
    "source_url": "https://github.com/mapull/chinese-dictionary",
    "license": "MIT",
    "license_url": "...",
    "generated_at": "..."
  },
  "entries": {
    "字": {
      "char": "字",
      "readings": ["..."],
      "definitions": ["..."],
      "total_strokes": 6
    }
  }
}
```

导入规则：

- 从 `char_base.json` 读取 `char`、`pinyin`、`strokes`。
- 从 `char_detail.json` 提取 `explanations[].content`，保留拼音前缀：`chē：...`。
- 只有 `simplified`/`modern` 而无 `content` 的记录不当作释义。
- 跳过空字符、多码位字符、空读音、无效记录；记录 warning。
- 不导入 `word.json`/`idiom.json`。
- 附 `LICENSE-chinese-dictionary.txt` 和数据 README。
- `source_version` 由构建命令显式传入；没有仓库 commit 时使用数据日期/本地导入版本字符串。

### 2. 字库模型

`DictionaryEntry` 增加：

```python
definition_source: str | None = None
definition_source_version: str | None = None
definition_source_license: str | None = None
definition_language: str = "en"  # "zh" | "en"
source_license: str = ""
```

`DictionaryRegistry` 实现现有 `AuthoritativeDictionary`：

```text
lookup(char):
  unihan  = source["unihan"].lookup(char)
  chinese = source["chinese"].lookup(char)

  readings/strokes/structure = unihan ? unihan : chinese
  definitions = chinese.definitions if available else unihan.definitions
  definition_source = 实际来源
  definition_language = "zh" or "en"
```

- Unihan 完全缺失时，才使用中文字典读音。
- 中文字典拼音不覆盖 Unihan。
- 两源都缺失返回 `None`。
- 单源加载失败隔离；其他源继续工作。

### 3. 查询路径

`lookup_confirmed`、`relookup`、`relookup_item` 字库路径改为：

```text
本地生词本
  -> DictionaryRegistry.lookup
       -> 命中：本地字库结果，source="local-dictionary"
       -> 未命中：本地字库未收录结果
  -> 保存/重查
```

- 不再调用 `_explain_authoritative`。
- 不再调用 `_lookup_model` 作为释义回退。
- 模型客户端只保留给识别阶段；模型配置门禁不变。
- 字库未命中显示“本地字库未收录”，保留手动输入/重查。

### 4. UI 与保存

- 字库释义标签区分：
  - `字库释义（汉语拼音辞典）`
  - `字库释义（Unihan，英文）`
  - `字库未提供释义`
- `来源/版本` 显示实际使用的源、版本和许可证。
- 字库事实只读。
- `ResultCard.edited_row()` 在没有模型解释字段时，用 `authoritative.definitions` 填充 TSV 的“现代义项”，拼音用 `authoritative.readings`。
- 英语兜底释义保存时保留内容，不标成中文字典释义。

## Risks / Trade-offs

- **mapull 覆盖有限**：15,827 个 Unihan 字没有可用释义；显示明确缺失，不调用模型。
- **数据准确性**：README 声明未严格校验；逐源展示来源和许可证，不冒充 Unihan。
- **拼音冲突**：4,700 个字的拼音集合有差异（部分为 `ɡ`/`g` 字符差异）；只使用 Unihan 读音。
- **保存回归**：字库-only 结果需要从事实生成 TSV，不能沿用模型解释字段的空值。
- **模型配置仍必需**：本次不改变识别门禁；用户仍需要配置模型才能进入查询流程。
- **构建数据体积**：只导入 character 数据并 gzip。

## Testing Strategy

- 转换脚本：多音字、行尾逗号、空 content、simplified-only、无效字符。
- Registry：混合来源、仅中文字典、仅 Unihan、英文兜底、两源缺失、单源损坏。
- Service：字库命中/未命中不调用模型；模型客户端异常不影响释义；多字路径一致。
- UI：来源标签、英文标注、未收录、保存行。
- 全量 pytest、ruff、mypy；exe 打包数据验证。

## Migration / Rollback

- 先生成并提交数据、许可证和 README。
- 再切 registry 和查询路径，最后改 UI/保存。
- 回滚：恢复单一字典与模型解释路径，移除新数据文件；TSV 格式和已保存数据不受影响。

## Open Questions

无阻塞问题。识别阶段去模型化另立变更。
