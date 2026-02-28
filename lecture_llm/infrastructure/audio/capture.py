"""
Audio capture.

Windows  → pyaudiowpatch WASAPI loopback (captures default audio output directly)
Linux    → FFmpeg PulseAudio / PipeWire monitor
macOS    → FFmpeg AVFoundation

Windows strategy:
  pyaudiowpatch exposes WASAPI loopback devices — virtual "inputs" that mirror
  whatever is playing on a physical output (headphones, speakers, monitor, etc.).
  No extra software required; no Voicemeeter routing needed.
  The default output device's loopback is used unless overridden.

  Device override: set LECTURE_LLM__AUDIO__INPUT_DEVICE to the loopback device
  name, e.g. "Headphones (LE-Black Diamond) [Loopback]".
  Run `lecture-llm devices` to list available loopback devices.

Non-Windows strategy:
  FFmpeg records system audio for `chunk_seconds`, writes one WAV file, exits.
  Loop restarts FFmpeg immediately for the next chunk.
"""

from __future__ import annotations

import asyncio
import logging
import platform
import shutil
import subprocess
import time
import wave
from pathlib import Path
from typing import AsyncIterator
from uuid import UUID

from lecture_llm.config import get_settings
from lecture_llm.core.domain import AudioChunkReady
from lecture_llm.core.exceptions import AudioCaptureError

logger = logging.getLogger(__name__)

_PLATFORM = platform.system()

# Runtime device override — set via API without restarting the app.
# None means "use the default output device loopback".
_runtime_device: str | None = None


def set_runtime_device(device: str) -> None:
    """Called by the API when the user picks a device from the UI."""
    global _runtime_device
    _runtime_device = device
    logger.info("Audio device override set to: %r", device)


def get_runtime_device() -> str | None:
    return _runtime_device


# ---------------------------------------------------------------------------
# Device listing
# ---------------------------------------------------------------------------

def list_audio_devices() -> list[str]:
    """
    Return a list of available audio capture device names.

    Windows: WASAPI loopback devices via pyaudiowpatch.
    Linux/macOS: FFmpeg device list.
    """
    if _PLATFORM == "Windows":
        return _list_wasapi_loopback_devices()

    cfg = get_settings().audio
    exe = cfg.ffmpeg_executable
    if _PLATFORM == "Darwin":
        cmd = [exe, "-f", "avfoundation", "-list_devices", "true", "-i", "dummy"]
    else:
        cmd = [exe, "-f", "pulse", "-list_devices", "true", "-i", "dummy"]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
        import re
        return [
            m.group(1)
            for line in result.stderr.splitlines()
            if (m := re.search(r'"([^"]+)"', line))
        ]
    except Exception as exc:
        logger.warning("Could not list audio devices: %s", exc)
        return []


def _list_wasapi_loopback_devices() -> list[str]:
    """Return names of all WASAPI loopback (output-mirror) devices."""
    try:
        import pyaudiowpatch as pyaudio
    except ImportError:
        return []
    p = pyaudio.PyAudio()
    try:
        devices = []
        for i in range(p.get_device_count()):
            info = p.get_device_info_by_index(i)
            if info.get("isLoopbackDevice"):
                devices.append(info["name"])
        return devices
    finally:
        p.terminate()


def _get_wasapi_loopback_info(device_name: str | None):
    """
    Return the pyaudio device-info dict for the requested loopback device.
    If device_name is None/empty, returns the default output device's loopback.
    """
    import pyaudiowpatch as pyaudio

    p = pyaudio.PyAudio()
    try:
        if device_name:
            for i in range(p.get_device_count()):
                info = p.get_device_info_by_index(i)
                if info.get("isLoopbackDevice") and device_name.lower() in info["name"].lower():
                    return dict(info)
            raise AudioCaptureError(
                f"WASAPI loopback device not found: {device_name!r}\n"
                "Run `lecture-llm devices` to list available devices."
            )
        else:
            return dict(p.get_default_wasapi_loopback())
    finally:
        p.terminate()


# ---------------------------------------------------------------------------
# Capture service
# ---------------------------------------------------------------------------

class FFmpegAudioCapture:
    """
    Implements the AudioCaptureService protocol.

    On Windows: uses pyaudiowpatch WASAPI loopback (no FFmpeg needed).
    On Linux/macOS: spawns FFmpeg per chunk.

    Async generator — yields one AudioChunkReady per completed WAV segment.
    """

    def __init__(self) -> None:
        self._stop_event = asyncio.Event()
        self._current_proc: asyncio.subprocess.Process | None = None  # FFmpeg only
        self._running = False

    @property
    def is_running(self) -> bool:
        return self._running

    async def stop_capture(self) -> None:
        logger.info("Stop capture requested")
        self._stop_event.set()
        if self._current_proc is not None:
            try:
                self._current_proc.terminate()
            except Exception:
                pass

    async def start_capture(
        self,
        lecture_id: UUID,
        output_dir: str,
        chunk_seconds: int,
    ) -> AsyncIterator[AudioChunkReady]:
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        self._stop_event.clear()
        self._running = True

        logger.info(
            "Audio capture started — lecture=%s  output=%s  chunk=%ds",
            lecture_id, output_dir, chunk_seconds,
        )

        try:
            if _PLATFORM == "Windows":
                async for event in self._wasapi_capture(lecture_id, output_path, chunk_seconds):
                    yield event
            else:
                async for event in self._ffmpeg_capture(lecture_id, output_path, chunk_seconds):
                    yield event
        except AudioCaptureError:
            raise
        except asyncio.CancelledError:
            logger.info("Audio capture task cancelled")
        except Exception as exc:
            raise AudioCaptureError(f"Unexpected capture error: {exc}") from exc
        finally:
            self._running = False

    # ------------------------------------------------------------------
    # Windows: pyaudiowpatch WASAPI loopback
    # ------------------------------------------------------------------

    async def _wasapi_capture(
        self,
        lecture_id: UUID,
        output_path: Path,
        chunk_seconds: int,
    ) -> AsyncIterator[AudioChunkReady]:
        try:
            import pyaudiowpatch as pyaudio
        except ImportError:
            raise AudioCaptureError(
                "pyaudiowpatch is required for Windows audio capture.\n"
                "Install it with: pip install pyaudiowpatch"
            )

        device_name = _runtime_device if _runtime_device is not None else get_settings().audio.input_device or None
        device_info = _get_wasapi_loopback_info(device_name)

        RATE = int(device_info["defaultSampleRate"])   # typically 48000
        CHANNELS = device_info["maxInputChannels"]      # typically 2
        FRAMES_PER_BUF = 1024
        FRAMES_PER_CHUNK = RATE * chunk_seconds

        logger.info(
            "WASAPI loopback: %s  rate=%d  ch=%d",
            device_info["name"], RATE, CHANNELS,
        )

        loop = asyncio.get_event_loop()
        sequence = 0
        lecture_start = time.monotonic()

        while not self._stop_event.is_set():
            chunk_file = output_path / f"chunk_{sequence:04d}.wav"
            chunk_start = time.monotonic() - lecture_start
            frames: list[bytes] = []
            frames_collected = 0

            p = pyaudio.PyAudio()
            stream = p.open(
                format=pyaudio.paInt16,
                channels=CHANNELS,
                rate=RATE,
                input=True,
                input_device_index=int(device_info["index"]),
                frames_per_buffer=FRAMES_PER_BUF,
            )

            try:
                while frames_collected < FRAMES_PER_CHUNK and not self._stop_event.is_set():
                    data = await loop.run_in_executor(
                        None,
                        lambda: stream.read(FRAMES_PER_BUF, exception_on_overflow=False),
                    )
                    frames.append(data)
                    frames_collected += FRAMES_PER_BUF
            finally:
                stream.stop_stream()
                stream.close()
                p.terminate()

            if self._stop_event.is_set():
                break

            # Write WAV in executor (blocking I/O)
            raw_audio = b"".join(frames)

            def _write_wav():
                with wave.open(str(chunk_file), "wb") as wf:
                    wf.setnchannels(CHANNELS)
                    wf.setsampwidth(2)   # int16 = 2 bytes
                    wf.setframerate(RATE)
                    wf.writeframes(raw_audio)

            await loop.run_in_executor(None, _write_wav)

            chunk_end = time.monotonic() - lecture_start
            logger.debug(
                "Captured chunk %d: %.1fs  size=%d bytes",
                sequence, chunk_end - chunk_start, len(raw_audio),
            )

            yield AudioChunkReady(
                lecture_id=lecture_id,
                sequence=sequence,
                audio_file=str(chunk_file),
                start_time=chunk_start,
                end_time=chunk_end,
            )
            sequence += 1

        logger.info("WASAPI capture stopped — %d chunks produced", sequence)

    # ------------------------------------------------------------------
    # Linux / macOS: FFmpeg per-chunk
    # ------------------------------------------------------------------

    async def _ffmpeg_capture(
        self,
        lecture_id: UUID,
        output_path: Path,
        chunk_seconds: int,
    ) -> AsyncIterator[AudioChunkReady]:
        cfg = get_settings().audio

        if not shutil.which(cfg.ffmpeg_executable):
            raise AudioCaptureError(
                f"FFmpeg not found: '{cfg.ffmpeg_executable}'. "
                "Install FFmpeg and ensure it is on your PATH."
            )

        sequence = 0
        lecture_start = time.monotonic()

        while not self._stop_event.is_set():
            chunk_file = str(output_path / f"chunk_{sequence:04d}.wav")
            chunk_start = time.monotonic() - lecture_start
            t_before = time.monotonic()

            cmd = _build_ffmpeg_command_unix(chunk_file, cfg, chunk_seconds)
            logger.debug("FFmpeg: %s", " ".join(cmd))

            try:
                proc = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.PIPE,
                )
                self._current_proc = proc
                _, stderr_bytes = await proc.communicate()
                self._current_proc = None
            except asyncio.CancelledError:
                break

            elapsed = time.monotonic() - t_before
            err = stderr_bytes.decode(errors="replace") if stderr_bytes else ""

            if proc.returncode not in (0, 1, -15):
                logger.error("FFmpeg exited with %d: %s", proc.returncode, err[-600:])
                if sequence == 0:
                    raise AudioCaptureError(
                        f"FFmpeg failed on first chunk (exit {proc.returncode}):\n{err[-600:]}"
                    )
                if elapsed < 2.0:
                    await asyncio.sleep(2.0 - elapsed)
                sequence += 1
                continue

            if self._stop_event.is_set():
                break

            if not Path(chunk_file).exists():
                logger.warning(
                    "Chunk not produced (exit=%d, %.1fs): %s | %s",
                    proc.returncode, elapsed, chunk_file, err[-300:],
                )
                if elapsed < 2.0:
                    await asyncio.sleep(2.0 - elapsed)
                sequence += 1
                continue

            chunk_end = time.monotonic() - lecture_start
            yield AudioChunkReady(
                lecture_id=lecture_id,
                sequence=sequence,
                audio_file=chunk_file,
                start_time=chunk_start,
                end_time=chunk_end,
            )
            sequence += 1

        logger.info("FFmpeg capture stopped — %d chunks produced", sequence)


def _build_ffmpeg_command_unix(output_path: str, audio_cfg, chunk_seconds: int) -> list[str]:
    exe = audio_cfg.ffmpeg_executable
    if _PLATFORM == "Darwin":
        device = audio_cfg.input_device or ":0"
        input_args = ["-f", "avfoundation", "-i", device]
    else:
        device = audio_cfg.input_device or "default.monitor"
        input_args = ["-f", "pulse", "-i", device]

    return (
        [exe, "-y"]
        + input_args
        + audio_cfg.extra_ffmpeg_flags
        + [
            "-t", str(chunk_seconds),
            "-ar", str(audio_cfg.sample_rate),
            "-ac", str(audio_cfg.channels),
            "-vn",
            "-loglevel", "error",
            output_path,
        ]
    )
