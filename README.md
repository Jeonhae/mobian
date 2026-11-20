# mobian

Windows 单机生僻字查询工具：数位板手写 → OpenAI 兼容视觉模型 → TSV 生词本。

## 安装与运行

```powershell
uv sync --extra dev
uv run python -m mobian
```

## 配置

在“设置”中填写：
- Base URL，例如 `https://api.example.com/v1`
- 模型名
- API Key（只保存在 Windows 凭据管理器）
- 生词本路径（默认在系统“文档/mobian/生词本.tsv”）

## 使用

1. 用数位板在画布上写一个字（或切到“多字”）。
2. 点“查询”，等待结果。
3. 可修改识别字后点“按字重查”。
4. 确认后点“保存全部成功项”。

## 生词本列

字、拼音、同音字、现代义项、文言语境例句、异体通假、专名读音、更新时间。

## 打包

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
```
