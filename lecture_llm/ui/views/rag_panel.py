"""Ask AI (RAG) panel with chat history."""

from __future__ import annotations

import threading
from uuid import UUID

import httpx
from PySide6.QtCore import Signal, Slot
from PySide6.QtGui import QColor, QFont, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


class RAGPanel(QWidget):
    # Cross-thread signals
    _answer_ready = Signal(str, str, str, bool)  # (query, answer, sources, grounded_in_lectures)
    _error_ready = Signal(str, str)               # (query, error_message)

    def __init__(self, api_base: str, parent=None) -> None:
        super().__init__(parent)
        self._api_base = api_base
        self._lecture_id: UUID | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        # Header row
        hdr_row = QHBoxLayout()
        hdr = QLabel("Ask AI (RAG)")
        hdr.setStyleSheet("font-weight: bold; font-size: 13px;")
        hdr_row.addWidget(hdr)
        hdr_row.addStretch()
        self._btn_clear = QPushButton("Clear")
        self._btn_clear.setFixedWidth(60)
        self._btn_clear.setToolTip("Clear chat history")
        self._btn_clear.clicked.connect(self._on_clear)
        hdr_row.addWidget(self._btn_clear)
        layout.addLayout(hdr_row)

        # Options row
        opt_row = QHBoxLayout()
        self._limit_to_lecture = QCheckBox("Limit to current lecture")
        self._limit_to_lecture.setChecked(True)
        opt_row.addWidget(self._limit_to_lecture)
        opt_row.addWidget(QLabel("Top-K:"))
        self._top_k = QSpinBox()
        self._top_k.setRange(1, 20)
        self._top_k.setValue(5)
        opt_row.addWidget(self._top_k)
        opt_row.addStretch()
        layout.addLayout(opt_row)

        # Chat history area (rich text for Q/A styling)
        self._chat = QTextEdit()
        self._chat.setReadOnly(True)
        self._chat.setFont(QFont("Segoe UI", 11))
        self._chat.setPlaceholderText("Your Q&A history will appear here…")
        layout.addWidget(self._chat, stretch=1)

        # Query input row
        q_row = QHBoxLayout()
        self._query_input = QLineEdit()
        self._query_input.setPlaceholderText("Ask a question about your lectures…")
        self._query_input.returnPressed.connect(self._on_query)
        q_row.addWidget(self._query_input)
        self._btn_ask = QPushButton("Ask")
        self._btn_ask.setFixedWidth(80)
        self._btn_ask.clicked.connect(self._on_query)
        q_row.addWidget(self._btn_ask)
        layout.addLayout(q_row)

        # Wire cross-thread signals
        self._answer_ready.connect(self._show_answer)
        self._error_ready.connect(self._show_error)

    def set_lecture(self, lecture_id: UUID) -> None:
        self._lecture_id = lecture_id

    @Slot()
    def _on_query(self) -> None:
        query = self._query_input.text().strip()
        if not query:
            return

        self._btn_ask.setEnabled(False)
        self._query_input.setEnabled(False)

        # Show the question immediately in chat
        self._append_question(query)
        self._query_input.clear()

        lecture_id_for_query = (
            self._lecture_id if self._limit_to_lecture.isChecked() else None
        )
        top_k = self._top_k.value()

        def _call():
            try:
                payload: dict = {"query": query, "top_k": top_k}
                if lecture_id_for_query:
                    payload["lecture_id"] = str(lecture_id_for_query)

                with httpx.Client(base_url=self._api_base, timeout=120.0) as client:
                    resp = client.post("/api/v1/rag/query", json=payload)

                if resp.status_code == 200:
                    data = resp.json()
                    answer = data["answer"]
                    grounded = data.get("grounded_in_lectures", True)
                    sources = data.get("sources", [])
                    src_text = "\n".join(
                        f"[{s['rank']}] {s['lecture_title']} "
                        f"{s['start_time']:.0f}s–{s['end_time']:.0f}s "
                        f"(score={s['similarity_score']:.2%})"
                        for s in sources
                    )
                    self._answer_ready.emit(query, answer, src_text, grounded)
                else:
                    err = resp.json().get("detail", resp.text)
                    self._error_ready.emit(query, str(err))
            except Exception as exc:
                self._error_ready.emit(query, str(exc))

        threading.Thread(target=_call, daemon=True).start()

    @Slot(str, str, str, bool)
    def _show_answer(self, query: str, answer: str, sources_text: str, grounded: bool) -> None:
        self._append_answer(answer, sources_text, grounded)
        self._btn_ask.setEnabled(True)
        self._query_input.setEnabled(True)
        self._query_input.setFocus()

    @Slot(str, str)
    def _show_error(self, query: str, message: str) -> None:
        self._append_error(message)
        self._btn_ask.setEnabled(True)
        self._query_input.setEnabled(True)

    @Slot()
    def _on_clear(self) -> None:
        self._chat.clear()

    # ── Chat rendering helpers ──────────────────────────────────────────

    def _append_question(self, text: str) -> None:
        cursor = self._chat.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)

        # Add spacing if not at start
        if not self._chat.document().isEmpty():
            cursor.insertText("\n")

        fmt = QTextCharFormat()
        fmt.setForeground(QColor("#569cd6"))
        fmt.setFontWeight(700)
        cursor.insertText("You: ", fmt)

        fmt2 = QTextCharFormat()
        fmt2.setForeground(QColor("#d4d4d4"))
        fmt2.setFontWeight(400)
        cursor.insertText(text + "\n", fmt2)

        self._chat.setTextCursor(cursor)
        self._chat.ensureCursorVisible()

    def _append_answer(self, answer: str, sources_text: str, grounded: bool = True) -> None:
        cursor = self._chat.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)

        # Label: "AI (Lectures):" in teal  OR  "AI (General knowledge):" in orange
        fmt_label = QTextCharFormat()
        fmt_label.setFontWeight(700)
        if grounded:
            fmt_label.setForeground(QColor("#4ec9b0"))   # teal — from lectures
            label = "AI \u2014 from your lectures: "
        else:
            fmt_label.setForeground(QColor("#ce9178"))   # orange — general knowledge
            label = "AI \u2014 general knowledge (not in lectures): "
        cursor.insertText(label, fmt_label)

        fmt_body = QTextCharFormat()
        fmt_body.setForeground(QColor("#d4d4d4"))
        fmt_body.setFontWeight(400)
        cursor.insertText(answer, fmt_body)

        if sources_text and grounded:
            cursor.insertText("\n", fmt_body)
            fmt_src = QTextCharFormat()
            fmt_src.setForeground(QColor("#858585"))
            fmt_src.setFont(QFont("Segoe UI", 10))
            cursor.insertText(sources_text, fmt_src)

        cursor.insertText("\n", fmt_body)

        self._chat.setTextCursor(cursor)
        self._chat.ensureCursorVisible()

    def _append_error(self, message: str) -> None:
        cursor = self._chat.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)

        fmt = QTextCharFormat()
        fmt.setForeground(QColor("#e74c3c"))
        cursor.insertText(f"Error: {message}\n", fmt)

        self._chat.setTextCursor(cursor)
        self._chat.ensureCursorVisible()
