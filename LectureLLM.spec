# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec for Lecture LLM.
Build with:  pyinstaller LectureLLM.spec --noconfirm
Or:          scripts\build_exe.bat
"""

import sys
from pathlib import Path

block_cipher = None

# Collect all faster-whisper / CTranslate2 data files
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

faster_whisper_datas = collect_data_files("faster_whisper")
ctranslate2_datas    = collect_data_files("ctranslate2")
ctranslate2_bins     = collect_dynamic_libs("ctranslate2")

a = Analysis(
    ["lecture_llm/main.py"],
    pathex=["."],
    binaries=ctranslate2_bins,
    datas=[
        *faster_whisper_datas,
        *ctranslate2_datas,
        (".env.example", "."),
    ],
    hiddenimports=[
        # PySide6
        "PySide6.QtCore",
        "PySide6.QtGui",
        "PySide6.QtWidgets",
        # faster-whisper / CTranslate2
        "faster_whisper",
        "faster_whisper.audio",
        "ctranslate2",
        # pyaudiowpatch
        "pyaudiowpatch",
        # SQLAlchemy async
        "sqlalchemy.dialects.sqlite",
        "aiosqlite",
        # pydantic
        "pydantic",
        "pydantic_settings",
        # uvicorn / fastapi
        "uvicorn.logging",
        "uvicorn.loops",
        "uvicorn.loops.auto",
        "uvicorn.protocols",
        "uvicorn.protocols.http",
        "uvicorn.protocols.http.auto",
        "uvicorn.protocols.websockets",
        "uvicorn.protocols.websockets.auto",
        "uvicorn.lifespan",
        "uvicorn.lifespan.on",
        "fastapi",
        # misc
        "structlog",
        "tenacity",
        "httpx",
        "numpy",
        "click",
        "rich",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "matplotlib",
        "scipy",
        "pandas",
        "PIL",
        "IPython",
        "jupyter",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="LectureLLM",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,          # no console window
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,              # add icon.ico here if you have one
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="LectureLLM",
)
