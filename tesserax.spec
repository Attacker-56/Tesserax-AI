# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_dynamic_libs, collect_data_files

binaries = []
binaries += collect_dynamic_libs("llama_cpp")
binaries += collect_dynamic_libs("vosk")
binaries += collect_dynamic_libs("_sounddevice_data")

datas = [("tesserax.ico", ".")]
datas += collect_data_files("llama_cpp")
datas += collect_data_files("vosk")

a = Analysis(
    ["app.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=[
        "win32com.client",
        "pywintypes",
        "pythoncom",
        "llama_cpp",
        "vosk",
        "sounddevice",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["matplotlib", "scipy", "PIL"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Tesserax",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon="tesserax.ico", # Bundles icon with the .exe!
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="Tesserax",
)
