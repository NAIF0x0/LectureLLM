"""
Main application window.

Layout:
  ┌─────────────────────────────────────────────────────┐
  │  Toolbar: [New Lecture] [Start] [Stop] [● 00:00:00] │
  ├──────────────┬──────────────────────────────────────┤
  │              │  [Lecture Title]                     │
  │  Lecture     │  Tab: Transcript | Summary | Ask AI  │
  │  List        │                                      │
  │              │  (content panel)                     │
  └──────────────┴──────────────────────────────────────┘
  │  Status bar                                         │
  └─────────────────────────────────────────────────────┘
"""

from __future__ import annotations

import logging
from uuid import UUID

import httpx
from PySide6.QtCore import QMetaObject, Qt, QTimer, Signal, Slot
from PySide6.QtGui import QAction, QFont
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QSplitter,
    QStatusBar,
    QTabWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from lecture_llm.config import get_settings
from lecture_llm.ui.styles import apply_stylesheet
from lecture_llm.ui.views.lecture_panel import LectureListPanel
from lecture_llm.ui.views.rag_panel import RAGPanel
from lecture_llm.ui.views.transcript_panel import TranscriptPanel

logger = logging.getLogger(__name__)

_API_BASE = "http://{host}:{port}"


class _RecordingIndicator(QWidget):
    """Pulsing red dot + elapsed-time label shown during recording."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 0, 6, 0)
        layout.setSpacing(6)

        self._dot = QLabel("●")
        self._dot.setStyleSheet("color: #e74c3c; font-size: 16px;")
        layout.addWidget(self._dot)

        self._time_label = QLabel("00:00:00")
        self._time_label.setStyleSheet("color: #e74c3c; font-weight: bold; font-size: 13px;")
        layout.addWidget(self._time_label)

        self._elapsed = 0
        self._pulse_on = True

        self._blink_timer = QTimer(self)
        self._blink_timer.setInterval(600)
        self._blink_timer.timeout.connect(self._blink)

        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(1000)
        self._tick_timer.timeout.connect(self._tick)

        self.hide()

    def start(self) -> None:
        self._elapsed = 0
        self._time_label.setText("00:00:00")
        self.show()
        self._blink_timer.start()
        self._tick_timer.start()

    def stop(self) -> None:
        self._blink_timer.stop()
        self._tick_timer.stop()
        self.hide()

    @Slot()
    def _blink(self) -> None:
        self._pulse_on = not self._pulse_on
        color = "#e74c3c" if self._pulse_on else "#7a1a1a"
        self._dot.setStyleSheet(f"color: {color}; font-size: 16px;")

    @Slot()
    def _tick(self) -> None:
        self._elapsed += 1
        h = self._elapsed // 3600
        m = (self._elapsed % 3600) // 60
        s = self._elapsed % 60
        self._time_label.setText(f"{h:02d}:{m:02d}:{s:02d}")


class _NewLectureDialog(QDialog):
    """Combined dialog for title + subject instead of two sequential QInputDialogs."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("New Lecture")
        self.setMinimumWidth(380)

        layout = QVBoxLayout(self)

        form = QFormLayout()
        self._title_edit = QLineEdit()
        self._title_edit.setPlaceholderText("e.g. Introduction to Thermodynamics")
        form.addRow("Title *", self._title_edit)

        self._subject_edit = QLineEdit()
        self._subject_edit.setPlaceholderText("e.g. Physics (optional)")
        form.addRow("Subject", self._subject_edit)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._validate)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._title_edit.returnPressed.connect(self._validate)

    def _validate(self) -> None:
        if self._title_edit.text().strip():
            self.accept()

    @property
    def title(self) -> str:
        return self._title_edit.text().strip()

    @property
    def subject(self) -> str | None:
        s = self._subject_edit.text().strip()
        return s or None


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        cfg = get_settings()
        self._api_base = _API_BASE.format(host=cfg.app.api_host, port=cfg.app.api_port)
        self._current_lecture_id: UUID | None = None
        self._recording_worker = None
        self._recording_lecture_id: UUID | None = None

        self.setWindowTitle(f"{cfg.app.app_name} v{cfg.app.version}")
        self.resize(1280, 800)

        # Apply global stylesheet
        apply_stylesheet(QApplication.instance())

        self._build_ui()
        self._connect_signals()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # ── Toolbar ─────────────────────────────────────────────────────
        toolbar = QToolBar("Main")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)

        self._act_new = QAction("+ New Lecture", self)
        self._act_start = QAction("▶ Start", self)
        self._act_stop = QAction("■ Stop", self)
        self._act_stop.setEnabled(False)
        self._act_summarize = QAction("Summarize", self)
        self._act_delete = QAction("🗑 Delete", self)

        toolbar.addAction(self._act_new)
        toolbar.addSeparator()
        toolbar.addAction(self._act_start)
        toolbar.addAction(self._act_stop)
        toolbar.addSeparator()
        toolbar.addAction(self._act_summarize)
        toolbar.addAction(self._act_delete)
        toolbar.addSeparator()

        # Recording indicator (pulsing dot + timer)
        self._rec_indicator = _RecordingIndicator()
        toolbar.addWidget(self._rec_indicator)

        # Spacer to push device picker to the right
        spacer = QWidget()
        spacer.setSizePolicy(
            spacer.sizePolicy().horizontalPolicy(),
            spacer.sizePolicy().verticalPolicy(),
        )
        from PySide6.QtWidgets import QSizePolicy
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        toolbar.addWidget(spacer)

        # Device picker
        toolbar.addWidget(QLabel("Audio: "))
        self._device_combo = QComboBox()
        self._device_combo.setMinimumWidth(220)
        self._device_combo.setToolTip(
            "Select audio output device for system audio capture.\n"
            "Leave as 'Default Output Device' to capture whatever is playing."
        )
        self._device_combo.addItem("Default Output Device", userData="")
        toolbar.addWidget(self._device_combo)

        self._btn_refresh_devices = QAction("↺", self)
        self._btn_refresh_devices.setToolTip("Refresh audio devices")
        toolbar.addAction(self._btn_refresh_devices)

        # ── Splitter: list | content ─────────────────────────────────────
        splitter = QSplitter(Qt.Orientation.Horizontal)
        layout.addWidget(splitter)

        self._lecture_panel = LectureListPanel(self._api_base)
        self._lecture_panel.setMinimumWidth(200)
        splitter.addWidget(self._lecture_panel)
        splitter.setStretchFactor(0, 1)

        # Right side: lecture title + tabs
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        self._lecture_title_label = QLabel("No lecture selected")
        self._lecture_title_label.setStyleSheet(
            "font-size: 15px; font-weight: bold; padding: 8px 12px;"
            "border-bottom: 1px solid #3c3c3c; color: #d4d4d4;"
        )
        right_layout.addWidget(self._lecture_title_label)

        self._tabs = QTabWidget()
        self._transcript_panel = TranscriptPanel()
        self._rag_panel = RAGPanel(self._api_base)

        self._tabs.addTab(self._transcript_panel, "Transcript")
        self._tabs.addTab(QWidget(), "Summary")
        self._tabs.addTab(self._rag_panel, "Ask AI")
        right_layout.addWidget(self._tabs)

        splitter.addWidget(right)
        splitter.setStretchFactor(1, 3)
        splitter.setSizes([260, 1020])

        # ── Status bar ───────────────────────────────────────────────────
        self._status_bar = QStatusBar()
        self.setStatusBar(self._status_bar)
        self._status_label = QLabel("Ready")
        self._status_bar.addWidget(self._status_label)

    def _connect_signals(self) -> None:
        self._act_new.triggered.connect(self._on_new_lecture)
        self._act_start.triggered.connect(self._on_start_recording)
        self._act_stop.triggered.connect(self._on_stop_recording)
        self._act_summarize.triggered.connect(self._on_summarize)
        self._act_delete.triggered.connect(self._on_delete_lecture)
        self._lecture_panel.lecture_selected.connect(self._on_lecture_selected)
        self._lecture_panel.lecture_deleted.connect(self._on_lecture_deleted)
        self._btn_refresh_devices.triggered.connect(self._load_devices)
        self._device_combo.currentIndexChanged.connect(self._on_device_changed)

        self._devices_loaded.connect(self._populate_device_combo)
        self._lecture_created_sig.connect(self._on_lecture_selected_str)
        self._start_worker_sig.connect(self._begin_worker_str)
        self._summary_ready.connect(self._show_summary)
        self._summary_failed.connect(self._on_summary_failed)
        self._lecture_title_loaded.connect(self._set_lecture_title)

        QTimer.singleShot(500, self._load_devices)

    # ------------------------------------------------------------------
    # Class-level signals
    # ------------------------------------------------------------------

    _lecture_created_sig = Signal(str)
    _start_worker_sig = Signal(str)
    _devices_loaded = Signal(list)
    _summary_ready = Signal(str)
    _summary_failed = Signal(str)
    _lecture_title_loaded = Signal(str)

    # ------------------------------------------------------------------
    # Slots
    # ------------------------------------------------------------------

    @Slot()
    def _on_new_lecture(self) -> None:
        dlg = _NewLectureDialog(self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        self._create_lecture_async(dlg.title, dlg.subject)

    @Slot()
    def _on_start_recording(self) -> None:
        if self._current_lecture_id is None:
            QMessageBox.warning(self, "No Lecture", "Select or create a lecture first.")
            return
        self._start_recording_async(self._current_lecture_id)

    @Slot()
    def _on_stop_recording(self) -> None:
        if self._recording_worker:
            self._recording_worker.request_stop()

    @Slot()
    def _on_summarize(self) -> None:
        if self._current_lecture_id is None:
            QMessageBox.warning(self, "No Lecture", "Select a lecture first.")
            return
        self._generate_summary_async(self._current_lecture_id)

    @Slot()
    def _on_delete_lecture(self) -> None:
        if self._current_lecture_id is None:
            QMessageBox.warning(self, "No Lecture", "Select a lecture first.")
            return
        title = self._lecture_title_label.text()
        reply = QMessageBox.question(
            self,
            "Delete Lecture",
            f'Delete "{title}"?\n\nThis will permanently remove the lecture and all its transcripts.',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self._delete_lecture_async(self._current_lecture_id)

    @Slot(str)
    def _on_lecture_selected_str(self, lecture_id_str: str) -> None:
        self._on_lecture_selected(UUID(lecture_id_str))

    @Slot(UUID)
    def _on_lecture_selected(self, lecture_id: UUID) -> None:
        self._current_lecture_id = lecture_id
        self._transcript_panel.load_lecture(lecture_id, self._api_base)
        self._rag_panel.set_lecture(lecture_id)
        self._set_status(f"Lecture selected: {lecture_id}")
        self._load_lecture_title(lecture_id)

    @Slot(UUID)
    def _on_lecture_deleted(self, lecture_id: UUID) -> None:
        if self._current_lecture_id == lecture_id:
            self._current_lecture_id = None
            self._lecture_title_label.setText("No lecture selected")
            self._transcript_panel._text.clear()

    @Slot(str, int)
    def _on_chunk_transcribed(self, text: str, sequence: int) -> None:
        self._transcript_panel.append_chunk(text, sequence)
        self._set_status(f"Chunk {sequence} transcribed ({len(text)} chars)")

    @Slot(str)
    def _on_recording_error(self, message: str) -> None:
        logger.error("Recording error: %s", message)
        self._set_status(f"Error: {message}", error=True)

    @Slot()
    def _on_recording_stopped(self) -> None:
        self._act_start.setEnabled(True)
        self._act_stop.setEnabled(False)
        self._rec_indicator.stop()
        self._set_status("Recording stopped")
        self._recording_worker = None
        if self._recording_lecture_id is not None:
            self._finish_recording_async(self._recording_lecture_id)
            self._recording_lecture_id = None

    # ------------------------------------------------------------------
    # Device picker
    # ------------------------------------------------------------------

    @Slot()
    def _load_devices(self) -> None:
        import threading

        self._device_combo.setEnabled(False)

        def _fetch():
            try:
                with httpx.Client(base_url=self._api_base, timeout=10.0) as client:
                    resp = client.get("/api/v1/system/devices")
                    if resp.status_code == 200:
                        data = resp.json()
                        self._devices_loaded.emit(data.get("devices", []))
                    else:
                        self._devices_loaded.emit([])
            except Exception as exc:
                logger.warning("Could not load devices: %s", exc)
                self._devices_loaded.emit([])

        threading.Thread(target=_fetch, daemon=True).start()

    @Slot(list)
    def _populate_device_combo(self, devices: list) -> None:
        self._device_combo.blockSignals(True)
        self._device_combo.clear()
        self._device_combo.addItem("Default Output Device", userData="")
        for d in devices:
            name = d.get("name", "")
            if name:
                self._device_combo.addItem(name, userData=name)
        self._device_combo.blockSignals(False)
        self._device_combo.setEnabled(True)
        count = self._device_combo.count() - 1
        self._set_status(f"Found {count} audio device(s)")

    @Slot(int)
    def _on_device_changed(self, index: int) -> None:
        import threading

        device_name = self._device_combo.itemData(index) or ""

        def _post():
            try:
                with httpx.Client(base_url=self._api_base, timeout=5.0) as client:
                    client.post(
                        "/api/v1/system/audio-device",
                        json={"device": device_name},
                    )
            except Exception as exc:
                logger.warning("Failed to set audio device: %s", exc)

        threading.Thread(target=_post, daemon=True).start()
        label = device_name if device_name else "Default Output Device"
        self._set_status(f"Audio device: {label}")

    # ------------------------------------------------------------------
    # Async API calls
    # ------------------------------------------------------------------

    def _load_lecture_title(self, lecture_id: UUID) -> None:
        import threading

        def _fetch():
            try:
                with httpx.Client(base_url=self._api_base, timeout=5.0) as client:
                    resp = client.get(f"/api/v1/lectures/{lecture_id}")
                    if resp.status_code == 200:
                        data = resp.json()
                        title = data.get("title", str(lecture_id)[:8])
                        subject = data.get("subject") or ""
                        display = f"{title}  —  {subject}" if subject else title
                        self._lecture_title_loaded.emit(display)
            except Exception:
                pass

        threading.Thread(target=_fetch, daemon=True).start()

    @Slot(str)
    def _set_lecture_title(self, title: str) -> None:
        self._lecture_title_label.setText(title)

    def _create_lecture_async(self, title: str, subject: str | None) -> None:
        import threading

        def _call():
            with httpx.Client(base_url=self._api_base) as client:
                resp = client.post(
                    "/api/v1/lectures/",
                    json={"title": title, "subject": subject},
                )
                if resp.status_code == 201:
                    data = resp.json()
                    lecture_id = str(data["id"])
                    QMetaObject.invokeMethod(
                        self._lecture_panel,
                        "refresh",
                        Qt.ConnectionType.QueuedConnection,
                    )
                    self._lecture_created_sig.emit(lecture_id)
                else:
                    logger.error("Create lecture failed: %d %s", resp.status_code, resp.text)

        threading.Thread(target=_call, daemon=True).start()

    def _start_recording_async(self, lecture_id: UUID) -> None:
        import threading

        def _call():
            with httpx.Client(base_url=self._api_base) as client:
                resp = client.post(f"/api/v1/lectures/{lecture_id}/start")
                if resp.status_code == 200:
                    self._start_worker_sig.emit(str(lecture_id))
                else:
                    logger.error("Start recording failed: %d %s", resp.status_code, resp.text)

        threading.Thread(target=_call, daemon=True).start()

    def _finish_recording_async(self, lecture_id: UUID) -> None:
        import threading

        def _call():
            try:
                with httpx.Client(base_url=self._api_base, timeout=10.0) as client:
                    client.post(f"/api/v1/lectures/{lecture_id}/finish")
            except Exception as exc:
                logger.warning("Could not mark lecture as finished: %s", exc)

        threading.Thread(target=_call, daemon=True).start()

    def _delete_lecture_async(self, lecture_id: UUID) -> None:
        import threading

        def _call():
            try:
                with httpx.Client(base_url=self._api_base, timeout=10.0) as client:
                    client.delete(f"/api/v1/lectures/{lecture_id}")
                QMetaObject.invokeMethod(
                    self._lecture_panel,
                    "refresh",
                    Qt.ConnectionType.QueuedConnection,
                )
            except Exception as exc:
                logger.warning("Delete lecture failed: %s", exc)

        self._current_lecture_id = None
        self._lecture_title_label.setText("No lecture selected")
        self._transcript_panel._text.clear()
        threading.Thread(target=_call, daemon=True).start()

    @Slot(str)
    def _begin_worker_str(self, lecture_id_str: str) -> None:
        self._begin_worker(UUID(lecture_id_str))

    def _begin_worker(self, lecture_id: UUID) -> None:
        from lecture_llm.ui.workers.recording_worker import RecordingWorker

        worker = RecordingWorker(lecture_id, parent=self)
        worker.chunk_transcribed.connect(self._on_chunk_transcribed)
        worker.recording_error.connect(self._on_recording_error)
        worker.recording_stopped.connect(self._on_recording_stopped)
        worker.start()
        self._recording_worker = worker
        self._recording_lecture_id = lecture_id

        self._act_start.setEnabled(False)
        self._act_stop.setEnabled(True)
        self._rec_indicator.start()
        self._set_status("Recording…")

    def _generate_summary_async(self, lecture_id: UUID) -> None:
        import threading

        def _call():
            try:
                with httpx.Client(base_url=self._api_base, timeout=180.0) as client:
                    resp = client.post(
                        f"/api/v1/lectures/{lecture_id}/summaries",
                        json={"summary_type": "detailed"},
                    )
                if resp.status_code == 201:
                    self._summary_ready.emit(resp.json()["content"])
                else:
                    try:
                        detail = resp.json().get("detail", resp.text)
                    except Exception:
                        detail = resp.text
                    self._summary_failed.emit(str(detail))
            except Exception as exc:
                self._summary_failed.emit(str(exc))

        threading.Thread(target=_call, daemon=True).start()
        self._set_status("Generating summary…")

    @Slot(str)
    def _on_summary_failed(self, message: str) -> None:
        self._set_status("Summary failed", error=True)
        QMessageBox.critical(
            self,
            "Summary Failed",
            f"{message}\n\nMake sure Ollama is running and the model is pulled:\n"
            "  ollama pull llama3.2\n"
            "  ollama pull nomic-embed-text",
        )

    def _show_summary(self, content: str) -> None:
        from PySide6.QtWidgets import QPlainTextEdit, QVBoxLayout

        tab = self._tabs.widget(1)
        if tab.layout() is None:
            lay = QVBoxLayout(tab)
            edit = QPlainTextEdit()
            edit.setReadOnly(True)
            edit.setFont(QFont("Segoe UI", 11))
            lay.addWidget(edit)
            tab.setProperty("_edit", edit)
        else:
            edit = tab.property("_edit")

        if edit:
            edit.setPlainText(content)
        self._tabs.setCurrentIndex(1)
        self._set_status("Summary ready")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _set_status(self, msg: str, error: bool = False) -> None:
        self._status_label.setText(msg)
        colour = "#e74c3c" if error else "#858585"
        self._status_label.setStyleSheet(f"color: {colour};")
