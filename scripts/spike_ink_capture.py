"""Temporary handwriting capture tool for the Ink segmentation spike.

Writes real handwriting samples to a temporary JSON file. Do not commit the
captured samples to the repository.
"""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path
from typing import Any

from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from mobian.ui.canvas import Canvas

DEFAULT_SAMPLES = [
    "四川",
    "川菜",
    "一心一意",
    "一帆风顺",
    "画蛇添足",
    "亡羊补牢",
    "小心翼翼",
    "凹凸不平",
    "八",
    "川",
    "小",
    "龙飞凤舞",
]


def _strokes_json(strokes: list[list[tuple[float, float, float]]]) -> list[list[list[float]]]:
    return [
        [[float(x), float(y), float(pressure)] for x, y, pressure in stroke]
        for stroke in strokes
    ]


class CaptureWindow(QMainWindow):
    def __init__(self, output: Path, samples: list[str]) -> None:
        super().__init__()
        self.output = output
        self.samples = samples
        self.index = 0
        self.records: list[dict[str, Any]] = []
        self.setWindowTitle("mobian Ink spike capture")
        self.resize(760, 560)

        self.sample_label = QLabel()
        self.sample_label.setWordWrap(True)
        self.canvas = Canvas()
        self.canvas.setFixedSize(700, 400)

        self.save_button = QPushButton("保存并下一个")
        self.skip_button = QPushButton("跳过")
        self.save_button.clicked.connect(self._save_and_next)
        self.skip_button.clicked.connect(self._skip)

        buttons = QHBoxLayout()
        buttons.addWidget(self.save_button)
        buttons.addWidget(self.skip_button)

        layout = QVBoxLayout()
        layout.addWidget(self.sample_label)
        layout.addWidget(self.canvas)
        layout.addLayout(buttons)
        central = QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)
        self._update_label()

    def _update_label(self) -> None:
        if self.index >= len(self.samples):
            self.sample_label.setText("采样完成，正在保存…")
            self.save_button.setEnabled(False)
            self.skip_button.setEnabled(False)
            return
        self.sample_label.setText(
            f"第 {self.index + 1}/{len(self.samples)} 个：请书写「{self.samples[self.index]}」"
        )

    def _record(self) -> None:
        self.records.append(
            {
                "sample_id": len(self.records),
                "intended_text": self.samples[self.index],
                "canvas_size": [self.canvas.width(), self.canvas.height()],
                "strokes": _strokes_json(self.canvas.strokes),
            }
        )

    def _advance(self) -> None:
        self.canvas.clear()
        self.index += 1
        self._update_label()
        if self.index >= len(self.samples):
            self._write()
            QMessageBox.information(self, "采样完成", f"已写入：{self.output}")
            self.close()

    def _save_and_next(self) -> None:
        if not self.canvas.strokes:
            QMessageBox.warning(self, "没有笔迹", "请先在画布上书写")
            return
        self._record()
        self._advance()

    def _skip(self) -> None:
        self._advance()

    def _write(self) -> None:
        self.output.parent.mkdir(parents=True, exist_ok=True)
        self.output.write_text(
            json.dumps(self.records, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(tempfile.gettempdir()) / "mobian-ink-spike" / "samples.json",
    )
    args = parser.parse_args()
    app = QApplication([])
    window = CaptureWindow(args.output, DEFAULT_SAMPLES)
    window.show()
    app.exec()


if __name__ == "__main__":
    main()
