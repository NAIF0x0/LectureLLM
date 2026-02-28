"""System-level endpoints: device listing, runtime settings."""

from __future__ import annotations

import re
import subprocess

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from lecture_llm.config import get_settings
from lecture_llm.infrastructure.audio.capture import (
    get_runtime_device,
    set_runtime_device,
)

router = APIRouter(prefix="/system", tags=["system"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class AudioDevice(BaseModel):
    name: str
    index: int


class DeviceListResponse(BaseModel):
    devices: list[AudioDevice]
    current: str   # active device name (empty = auto-detect)


class SetDeviceRequest(BaseModel):
    device: str    # empty string = auto-detect first available device


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _list_platform_devices() -> list[AudioDevice]:
    """
    List audio capture devices for the current platform.
    Windows: WASAPI loopback devices via pyaudiowpatch.
    Others: FFmpeg device list.
    """
    import platform as _platform
    if _platform.system() == "Windows":
        return _list_wasapi_loopback_devices()
    return _list_ffmpeg_devices()


def _list_wasapi_loopback_devices() -> list[AudioDevice]:
    try:
        import pyaudiowpatch as pyaudio
    except ImportError:
        raise HTTPException(
            status_code=503,
            detail="pyaudiowpatch not installed. Run: pip install pyaudiowpatch",
        )
    p = pyaudio.PyAudio()
    devices: list[AudioDevice] = []
    try:
        index = 0
        for i in range(p.get_device_count()):
            info = p.get_device_info_by_index(i)
            if info.get("isLoopbackDevice"):
                devices.append(AudioDevice(name=info["name"], index=index))
                index += 1
    finally:
        p.terminate()
    return devices


def _list_ffmpeg_devices() -> list[AudioDevice]:
    cfg = get_settings().audio
    exe = cfg.ffmpeg_executable
    try:
        result = subprocess.run(
            [exe, "-f", "dshow", "-list_devices", "true", "-i", "dummy"],
            capture_output=True, text=True, timeout=8,
        )
    except FileNotFoundError:
        raise HTTPException(
            status_code=503,
            detail=f"FFmpeg not found at '{exe}'. Install FFmpeg and add it to PATH.",
        )
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=503, detail="FFmpeg timed out listing devices.")

    devices: list[AudioDevice] = []
    index = 0
    for line in result.stderr.splitlines():
        if "(audio)" not in line:
            continue
        m = re.search(r'"([^"]+)"', line)
        if m:
            name = m.group(1)
            if not name.startswith("@"):
                devices.append(AudioDevice(name=name, index=index))
                index += 1
    return devices


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.get("/devices", response_model=DeviceListResponse)
async def list_devices() -> DeviceListResponse:
    """
    List available audio capture devices for the current platform.
    Windows: WASAPI loopback devices (one per output device).
    The UI uses this to populate the device picker.
    """
    devices = _list_platform_devices()
    current = get_runtime_device() or ""
    return DeviceListResponse(devices=devices, current=current)


@router.post("/audio-device", response_model=dict)
async def set_audio_device(body: SetDeviceRequest) -> dict:
    """
    Set the audio capture device at runtime.
    Takes effect immediately on the next recording — no restart needed.
    """
    set_runtime_device(body.device)
    return {"device": body.device, "status": "ok"}
