"""
Lecture LLM — application entry point.

Launches two concurrent processes:
  1. FastAPI server (uvicorn, in a background daemon thread)
  2. PySide6 GUI (on the main thread — required by Qt)

Usage:
  lecture-llm           # full GUI + API
  lecture-llm api       # API server only (headless)
  lecture-llm --help
"""

from __future__ import annotations

import logging
import sys
import threading
import time

import click
import uvicorn

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# API server bootstrap (runs in a daemon thread)
# ---------------------------------------------------------------------------

def _run_api(host: str, port: int, log_level: str) -> None:
    """Start the uvicorn server. Intended to run in a background daemon thread."""
    from lecture_llm.api.app import create_app

    config = uvicorn.Config(
        app=create_app(),
        host=host,
        port=port,
        log_level=log_level.lower(),
        loop="asyncio",
        # Do NOT use workers > 1 — SQLite WAL handles concurrency at DB level
        workers=1,
    )
    server = uvicorn.Server(config)
    server.run()


def start_api_thread(host: str, port: int, log_level: str) -> None:
    """Launch the FastAPI server in a background daemon thread."""
    t = threading.Thread(
        target=_run_api,
        args=(host, port, log_level),
        daemon=True,
        name="lecture-llm-api",
    )
    t.start()
    logger.info("API server starting on http://%s:%d", host, port)


def wait_for_api(host: str, port: int, timeout: float = 10.0) -> bool:
    """Poll until the API is accepting connections or timeout expires."""
    import httpx

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with httpx.Client() as client:
                resp = client.get(f"http://{host}:{port}/health", timeout=1.0)
                if resp.status_code == 200:
                    logger.info("API is up and healthy")
                    return True
        except Exception:
            pass
        time.sleep(0.3)
    logger.warning("API did not become ready within %.1fs", timeout)
    return False


# ---------------------------------------------------------------------------
# GUI bootstrap
# ---------------------------------------------------------------------------

def run_gui() -> int:
    """Launch the PySide6 application. Returns exit code."""
    from PySide6.QtWidgets import QApplication

    from lecture_llm.ui.views.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName("Lecture LLM")
    app.setOrganizationName("LectureLLM")

    window = MainWindow()
    window.show()

    return app.exec()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

@click.group(invoke_without_command=True)
@click.pass_context
def main(ctx: click.Context) -> None:
    """Lecture LLM — offline AI knowledge engine for students."""
    if ctx.invoked_subcommand is None:
        # Default: start full application (API + GUI)
        ctx.invoke(run_full)


@main.command("run")
def run_full() -> None:
    """Start the full application (API + GUI)."""
    from lecture_llm.config import get_settings
    from lecture_llm.logging_config import configure_logging

    cfg = get_settings()
    configure_logging(cfg.app.log_level, cfg.paths.logs_dir)

    logger.info("Starting %s v%s", cfg.app.app_name, cfg.app.version)

    # Start API in background
    start_api_thread(cfg.app.api_host, cfg.app.api_port, cfg.app.log_level)

    # Wait for API to be ready before showing GUI
    api_ready = wait_for_api(cfg.app.api_host, cfg.app.api_port)
    if not api_ready:
        logger.warning("API not ready — GUI may not function correctly")

    # Launch GUI (blocks until window closed)
    code = run_gui()
    sys.exit(code)


@main.command("devices")
def list_devices() -> None:
    """List available audio input/output devices for FFmpeg capture."""
    from lecture_llm.infrastructure.audio.capture import list_audio_devices

    print("\nDetecting audio devices via FFmpeg...\n")
    devices = list_audio_devices()
    if devices:
        for line in devices:
            print(" ", line)
    else:
        print("  No devices found or FFmpeg not on PATH.")
    print(
        "\nTo use a specific device set in .env:\n"
        "  LECTURE_LLM__AUDIO__INPUT_DEVICE=<device name>\n"
        "\nOn Windows, WASAPI loopback with empty device name captures the\n"
        "default output (speakers/headphones) automatically.\n"
    )


@main.command("api")
@click.option("--host", default="127.0.0.1", show_default=True)
@click.option("--port", default=8765, show_default=True)
@click.option("--log-level", default="INFO", show_default=True)
def run_api_only(host: str, port: int, log_level: str) -> None:
    """Start the API server only (no GUI). Useful for scripting."""
    from lecture_llm.logging_config import configure_logging

    configure_logging(log_level)
    logger.info("Starting API-only mode on http://%s:%d", host, port)
    _run_api(host, port, log_level)


if __name__ == "__main__":
    main()
