"""Left-side lecture list panel with status badges and context menu."""

from __future__ import annotations

import threading
from uuid import UUID

import httpx
from PySide6.QtCore import Qt, QTimer, Signal, Slot
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from lecture_llm.ui.styles import STATUS_COLORS


class LectureListPanel(QWidget):
    lecture_selected = Signal(UUID)
    lecture_deleted = Signal(UUID)

    # Internal signal — emitted from background thread, slot runs on GUI thread
    _items_ready = Signal(list)

    def __init__(self, api_base: str, parent=None) -> None:
        super().__init__(parent)
        self._api_base = api_base
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(4, 4, 4, 4)
        self._layout.setSpacing(4)

        self._label = QLabel("Lectures")
        self._label.setStyleSheet("font-weight: bold; font-size: 13px; padding: 2px 0;")
        self._layout.addWidget(self._label)

        self._list = QListWidget()
        self._list.setFont(QFont("Segoe UI", 11))
        self._list.itemClicked.connect(self._on_item_clicked)
        self._list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._list.customContextMenuRequested.connect(self._show_context_menu)
        self._layout.addWidget(self._list)

        self._lectures: dict[str, dict] = {}

        self._items_ready.connect(self._populate)

        self._timer = QTimer(self)
        self._timer.setInterval(5000)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()

        self.refresh()

    @Slot()
    def refresh(self) -> None:
        """Start a background fetch. Can be called from any thread."""
        def _fetch():
            try:
                with httpx.Client(base_url=self._api_base, timeout=5.0) as client:
                    resp = client.get("/api/v1/lectures/")
                    if resp.status_code == 200:
                        data = resp.json()
                        self._items_ready.emit(data.get("items", []))
            except Exception:
                pass

        threading.Thread(target=_fetch, daemon=True).start()

    @Slot(list)
    def _populate(self, items: list) -> None:
        """Always runs on the GUI thread."""
        # Remember currently selected item
        selected_id: str | None = None
        cur = self._list.currentItem()
        if cur:
            selected_id = cur.data(Qt.ItemDataRole.UserRole)

        self._list.clear()
        self._lectures = {}

        for lecture in items:
            status = lecture.get("status", "DRAFT")
            color_hex = STATUS_COLORS.get(status, "#888888")

            # Build a two-line display: title + status badge
            title = lecture["title"]
            item = QListWidgetItem(f"{title}")
            item.setData(Qt.ItemDataRole.UserRole, lecture["id"])
            item.setData(Qt.ItemDataRole.UserRole + 1, status)

            # Color the item text based on status
            item.setForeground(QColor(color_hex))

            # Tooltip with extra info
            subject = lecture.get("subject") or ""
            tooltip = f"Status: {status}"
            if subject:
                tooltip += f"\nSubject: {subject}"
            item.setToolTip(tooltip)

            self._list.addItem(item)
            self._lectures[lecture["id"]] = lecture

        # Restore selection
        if selected_id:
            for i in range(self._list.count()):
                if self._list.item(i).data(Qt.ItemDataRole.UserRole) == selected_id:
                    self._list.setCurrentRow(i)
                    break

    @Slot(QListWidgetItem)
    def _on_item_clicked(self, item: QListWidgetItem) -> None:
        lecture_id = UUID(item.data(Qt.ItemDataRole.UserRole))
        self.lecture_selected.emit(lecture_id)

    @Slot()
    def _show_context_menu(self, pos) -> None:
        item = self._list.itemAt(pos)
        if item is None:
            return

        lecture_id_str = item.data(Qt.ItemDataRole.UserRole)
        title = item.text()

        menu = QMenu(self)
        act_delete = menu.addAction("Delete lecture…")
        act_delete.setIcon(self.style().standardIcon(
            self.style().StandardPixmap.SP_TrashIcon
        ))

        action = menu.exec(self._list.mapToGlobal(pos))
        if action == act_delete:
            self._confirm_delete(lecture_id_str, title)

    def _confirm_delete(self, lecture_id_str: str, title: str) -> None:
        reply = QMessageBox.question(
            self,
            "Delete Lecture",
            f'Delete "{title}"?\n\nThis will permanently remove the lecture and all its transcripts.',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        def _delete():
            try:
                with httpx.Client(base_url=self._api_base, timeout=10.0) as client:
                    client.delete(f"/api/v1/lectures/{lecture_id_str}")
            except Exception:
                pass
            self._items_ready.emit([])   # trigger a real refresh
            self.refresh()

        threading.Thread(target=_delete, daemon=True).start()
        self.lecture_deleted.emit(UUID(lecture_id_str))
