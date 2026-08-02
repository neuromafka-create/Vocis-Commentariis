# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Vocis (one-dir, shareable via Inno Setup)."""

from __future__ import annotations

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_dynamic_libs

block_cipher = None
ROOT = Path(SPECPATH)

datas: list = [
    (str(ROOT / "resources" / "icons" / "vocis.ico"), "resources/icons"),
]
binaries: list = []
hiddenimports: list = [
    "keyboard",
    "sounddevice",
    "numpy",
    "faster_whisper",
    "ctranslate2",
    "av",
    "tokenizers",
    "onnxruntime",
    "huggingface_hub",
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
]

# Pull in package data / native libs for STT stack
for pkg in (
    "faster_whisper",
    "ctranslate2",
    "onnxruntime",
    "tokenizers",
    "av",
    "huggingface_hub",
):
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception as exc:  # noqa: BLE001
        print(f"[vocis.spec] collect_all({pkg}) skipped: {exc}", file=sys.stderr)

try:
    binaries += collect_dynamic_libs("ctranslate2")
except Exception:
    pass

try:
    binaries += collect_dynamic_libs("onnxruntime")
except Exception:
    pass

# sounddevice ships PortAudio DLL on Windows
try:
    d, b, h = collect_all("sounddevice")
    datas += d
    binaries += b
    hiddenimports += h
except Exception:
    pass

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "matplotlib",
        "pytest",
        "unittest",
        "IPython",
        "notebook",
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
    name="Vocis",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,  # GUI app, no black console
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / "resources" / "icons" / "vocis.ico"),
    version=str(ROOT / "installer" / "file_version_info.txt")
    if (ROOT / "installer" / "file_version_info.txt").exists()
    else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Vocis",
)
