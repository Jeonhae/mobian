# Ink Whole-Canvas vs App Segmentation Experiment

**Date:** 2026-11-30

**Environment:** Windows 11, Python 3.12, Microsoft Chinese (Simplified) handwriting recognizer available.

**Samples:** 12 real handwriting samples collected through `scripts/spike_ink_capture.py`. Raw stroke JSON was kept only in the temporary directory and is not included in this report.

## Method

For each sample:

1. Current app path: `segment_strokes` → per-group `WindowsInkRecognizer.recognize`.
2. Whole-canvas path: all strokes in one `InkStrokeContainer` → `recognize_async(ALL)` raw results.

The whole-canvas path was recorded without the production single-character filter, so multi-character candidates were preserved.

## Results

| Intended | App groups | App per-group top-1 | Whole results | Whole top-1 | Whole top-3 |
|---|---:|---|---:|---|---|
| 四川 | 4 | 四 / ) / 丨 / 丨 | 1 | 四川 | 四川 / 罒川 / 回川 |
| 川菜 | 4 | 丿 / 丿 / 丨 / 菜 | 1 | 川菜 | 川菜 / m菜 / 灬菜 |
| 一心一意 | error | — | 1 | 一心一意 | 一心一意 / 一炼一意 / 一公一意 |
| 一帆风顺 | 5 | 一 / 帆 / 风 / ” / 顶 | 1 | 一帆风顺 | 一帆风顺 / 一帧风顺 / 一帕风顺 |
| 画蛇添足 | 3 | 画 / 蛇 / — | 1 | 画蛇添足 | 画蛇添足 / 岛蛇添足 / 面蛇添足 |
| 亡羊补牢 | 4 | 亡 / 羊 / 补 / 牢 | 1 | 亡羊补牢 | 亡羊补牢 / 亡羊袱牢 / 亡羊袜牢 |
| 小心翼翼 | error | — | 1 | 小心翼翼 | 小心翼翼 / 水心翼翼 / 少心翼翼 |
| 凹凸不平 | 4 | 凹 / 凸 / 不 / 平 | 1 | 凹凸不平 | 凹凸不平 / 阿凸不平 / 叮凸不平 |
| 八 | 2 | 丿 / 、 | 1 | 八 | 八 / 入 / 儿 |
| 川 | 3 | 丨 / 丨 / 丨 | 1 | 川 | 川 / m / … |
| 小 | 3 | 丨 / ) / 丶 | 1 | 小 | 小 / 忄 / 丿 |
| 龙飞凤舞 | 3 | 龙 / 飞 / — | 1 | 龙飞凤舞 | 龙飞凤舞 / 龚飞凤舞 / 尤飞凤舞 |

## Findings

- **Whole Ink produced the intended text as top-1 for 12/12 samples.**
- **App segmentation produced the expected group count for only 2/12 samples** (`亡羊补牢`, `凹凸不平`).
- Whole Ink returned **one recognition result per canvas**, containing all strokes; it did not return per-character results in this experiment.
- Whole-result strokes covered all input strokes with no duplicates in all 12 samples.
- Multi-component single characters (`八`, `川`, `小`) were split by the app but recognized correctly by whole Ink.
- Multi-character words that app segmentation failed on (`一心一意`, `小心翼翼`) were recognized correctly by whole Ink.

## Interpretation

Whole-canvas Windows Ink is substantially better at **text recognition and layout** for these samples, but it does not directly provide the per-character candidate groups that the current UI needs.

```text
Whole Ink:
  excellent: "what text is this?"
  missing:   "give me candidate[3] for each character"
```

## Possible Next Steps

1. **Use whole Ink as a word-level result/fallback**
   - When app segmentation fails or produces an implausible group count, show the whole-Ink text as a word result.
   - Keep per-character results for the groups that do exist.

2. **Use whole Ink as a grouping validator**
   - Compare the whole text length/characters with the app group count.
   - If they disagree, fall back or ask for confirmation.

3. **Do not replace per-character UI with whole Ink yet**
   - One result containing all strokes cannot populate each group's candidates/source PNG.

## Limitations

- 12 samples only; directional result, not a full benchmark.
- One Windows/Chinese recognizer version.
- Only one writer and one handwriting style.
- No per-character stroke mapping was exposed by the whole result.

## Artifacts and Cleanup

- Retained: `scripts/spike_ink_capture.py`, `scripts/spike_ink_compare.py`, and this anonymous report.
- Deleted: raw sample JSON and the temporary comparison output under `%TEMP%\mobian-ink-spike\`. No real handwriting strokes are committed.
- Production UI, recognition, lookup, favorites, and TSV paths were not modified.
