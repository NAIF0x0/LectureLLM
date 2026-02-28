"""Right-side live transcript viewer panel."""

from __future__ import annotations

import threading
from uuid import UUID

import httpx
from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtGui import QFont, QTextOption
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

# Unicode ranges that indicate right-to-left scripts (Arabic, Hebrew, etc.)
_RTL_RANGES = (
    (0x0600, 0x06FF),  # Arabic
    (0x0750, 0x077F),  # Arabic Supplement
    (0x08A0, 0x08FF),  # Arabic Extended-A
    (0xFB50, 0xFDFF),  # Arabic Presentation Forms-A
    (0xFE70, 0xFEFF),  # Arabic Presentation Forms-B
    (0x0590, 0x05FF),  # Hebrew
)


def _is_rtl_text(text: str, sample: int = 80) -> bool:
    """Return True if the majority of sampled characters are RTL."""
    rtl_count = 0
    checked = 0
    for ch in text[:sample]:
        cp = ord(ch)
        if any(lo <= cp <= hi for lo, hi in _RTL_RANGES):
            rtl_count += 1
        if ch.isalpha():
            checked += 1
    if checked == 0:
        return False
    return (rtl_count / checked) > 0.4


class TranscriptPanel(QWidget):
    _text_ready = Signal(str, str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        # Header row: title + word count + export button
        header_row = QHBoxLayout()
        self._header = QLabel("Transcript")
        self._header.setStyleSheet("font-weight: bold; font-size: 13px;")
        header_row.addWidget(self._header)
        header_row.addStretch()

        self._word_count_label = QLabel("")
        self._word_count_label.setStyleSheet("color: #858585; font-size: 11px;")
        header_row.addWidget(self._word_count_label)

        self._btn_export = QPushButton("Export")
        self._btn_export.setFixedWidth(70)
        self._btn_export.setToolTip("Save transcript as a text file")
        self._btn_export.clicked.connect(self._on_export)
        header_row.addWidget(self._btn_export)

        layout.addLayout(header_row)

        self._text = QPlainTextEdit()
        self._text.setReadOnly(True)
        self._text.setFont(QFont("Segoe UI", 11))
        self._text.setPlaceholderText("Transcript will appear here as recording progresses…")
        self._text.textChanged.connect(self._update_word_count)
        layout.addWidget(self._text)

        self._text_ready.connect(self._set_text)

    def load_lecture(self, lecture_id: UUID, api_base: str) -> None:
        """Load existing transcript from API when a lecture is selected."""
        self._text.clear()
        self._header.setText("Transcript  (loading…)")
        self._word_count_label.setText("")

        lecture_id_str = str(lecture_id)

        def _fetch():
            try:
                with httpx.Client(base_url=api_base, timeout=10.0) as client:
                    resp = client.get(f"/api/v1/lectures/{lecture_id_str}/transcript")
                    if resp.status_code == 200:
                        data = resp.json()
                        text = data.get("full_text", "")
                        self._text_ready.emit(text, lecture_id_str)
            except Exception:
                pass

        threading.Thread(target=_fetch, daemon=True).start()

    @Slot(str, str)
    def _set_text(self, text: str, lecture_id_str: str) -> None:
        self._text.setPlainText(text)
        self._header.setText(f"Transcript  [{lecture_id_str[:8]}…]")
        self._apply_text_direction(text)

    @Slot(str, int)
    def append_chunk(self, text: str, sequence: int) -> None:
        """Called live during recording for each new transcribed chunk."""
        if not text.strip():
            return
        if self._text.toPlainText():
            self._text.appendPlainText("")
        self._text.appendPlainText(text)
        sb = self._text.verticalScrollBar()
        sb.setValue(sb.maximum())
        self._apply_text_direction(self._text.toPlainText())

    def _apply_text_direction(self, text: str) -> None:
        """Switch between LTR and RTL layout based on content language."""
        opt = QTextOption()
        if _is_rtl_text(text):
            self._text.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
            opt.setAlignment(Qt.AlignmentFlag.AlignRight)
        else:
            self._text.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
            opt.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self._text.document().setDefaultTextOption(opt)

    @Slot()
    def _update_word_count(self) -> None:
        text = self._text.toPlainText()
        words = len(text.split()) if text.strip() else 0
        if words:
            self._word_count_label.setText(f"{words:,} words")
        else:
            self._word_count_label.setText("")

    @Slot()
    def _on_export(self) -> None:
        text = self._text.toPlainText()
        if not text.strip():
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Transcript", "transcript.txt", "Text Files (*.txt)"
        )
        if path:
            try:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text)
            except OSError:
                pass
