# Unihan 内置数据

`unihan.json.gz` 是 mobian 离线查询生僻字时使用的权威字库快照，由 Unicode 官方
Unihan 数据生成。运行时由 `mobian.infra.unihan.UnihanDictionary` 通过
`importlib.resources` 读取，不需要网络。

## 数据来源

| 项目 | 值 |
|---|---|
| 数据源 | Unicode Unihan Database |
| 版本 | Unicode 18.0.0 |
| 下载 URL | https://www.unicode.org/Public/18.0.0/ucd/Unihan.zip |
| 许可证 | Unicode License V3 |
| 许可证链接 | https://www.unicode.org/license.txt |
| 许可证文本 | `src/mobian/data/LICENSE-Unicode.txt` |
| 生成文件 | `src/mobian/data/unihan.json.gz` |

本仓库内置的数据以 `kMandarin`（读音）为必需字段、`kDefinition`（释义）为可选
字段：字符只要至少有一条读音就会收录，没有释义时 `definitions` 为空数组。共
44,355 条，其中 U+20000–U+2FFFF 段（扩展 B 区及以后的主要生僻字区）16,289
条；仅有释义而没有读音的 1,141 条记录会被跳过。数据文件本身受 Unicode License
V3 约束；使用、复制或分发该数据时请遵守许可证条款。完整许可证文本随包保存在
`src/mobian/data/LICENSE-Unicode.txt`，PyInstaller 构建通过 `--collect-data mobian`
一并收集 `src/mobian/data` 下的数据文件。

## 字段映射

构建脚本从 Unihan 压缩包中的 `Unihan_Readings.txt` 和
`Unihan_IRGSources.txt` 读取以下字段：

| Unihan 字段 | JSON 字段 | 说明 |
|---|---|---|
| `kMandarin` | `readings` | 必需；普通话拼音列表，同一行内的多个空格分隔值会拆分 |
| `kDefinition` | `definitions` | 可选；英文释义列表，每个 `kDefinition` 行对应一条，缺失时为空数组 |
| `kTotalStrokes` | `total_strokes` | 可选；总笔画数（正整数），无效值会被跳过 |
| `kRSUnicode` | `radical_stroke` | 可选；部首与笔画信息，保留原始字符串（如 `96.5`） |

输出结构：

```json
{
  "meta": {
    "source": "Unihan",
    "source_version": "18.0.0",
    "source_url": "https://www.unicode.org/Public/18.0.0/ucd/Unihan.zip",
    "license": "Unicode License V3",
    "license_url": "https://www.unicode.org/license.txt",
    "generated_at": "YYYY-MM-DDTHH:MM:SSZ"
  },
  "entries": {
    "㺷": {
      "char": "㺷",
      "readings": ["xù"],
      "definitions": ["(same as 珬) a kind of jade (jade decorative article for a horse)"],
      "total_strokes": 9,
      "radical_stroke": "96.5"
    }
  }
}
```

## 重新生成

1. 下载固定版本的官方压缩包：

   ```powershell
   curl.exe -L --fail -o Unihan.zip "https://www.unicode.org/Public/18.0.0/ucd/Unihan.zip"
   ```

2. 运行构建脚本（使用项目环境，避免 `uv sync` 改动）：

   ```powershell
   uv run --no-sync python scripts/build_unihan_data.py `
     --input Unihan.zip `
     --output src/mobian/data/unihan.json.gz `
     --source-version "18.0.0" `
     --source-url "https://www.unicode.org/Public/18.0.0/ucd/Unihan.zip"
   ```

3. 运行回归测试：

   ```powershell
   uv run --no-sync pytest tests/infra/test_unihan_data.py tests/infra/test_unihan.py -q
   ```

升级 Unicode 版本时，必须同时更新本 README 中的版本、URL、生成命令和上方
`meta.source_version`，然后重新生成并提交 `unihan.json.gz`。构建过程会跳过
格式错误的行并输出 warning；缺少 `kMandarin` 读音的记录（包括仅有释义的记录）
不会写入数据文件。
