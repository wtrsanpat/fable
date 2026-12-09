# -*- mode: python ; coding: utf-8 -*-
"""Build Fable.app with PyInstaller: pyinstaller Fable.spec --noconfirm"""

from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

RAIZ = Path(SPECPATH)

datas = [
    (str(RAIZ / "static"), "static"),
    (str(RAIZ / "renderer" / "fonts"), "fonts"),
    (str(RAIZ / "references"), "references"),
    (str(RAIZ / "SETUP.md"), "."),
    (str(RAIZ / "README.md"), "."),
    (str(RAIZ / "LICENSE"), "."),
    (str(RAIZ / "CREDITS.md"), "."),
]

hiddenimports = [
    "app", "ui_pipeline", "model_hub", "paths", "gerar_video", "narracao_automatica",
    "qwen_api", "engine", "engine.__main__", "engine.kit", "engine.shots",
    "engine.sets", "engine.props", "engine.fx", "engine.audio", "engine.render",
    "engine.timeline", "engine.timing", "kokoro_onnx", "soundfile",
    "uvicorn.logging", "uvicorn.loops.auto", "uvicorn.loops.asyncio",
    "uvicorn.protocols.http.auto", "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.websockets.auto", "uvicorn.lifespan.on",
]

binaries = []
for pacote in ("mlx", "mlx_lm", "onnxruntime", "skia", "kokoro_onnx", "huggingface_hub",
               "espeakng_loader", "phonemizer", "webview"):
    try:
        d, b, h = collect_all(pacote)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception:
        pass

# espeakng_loader finds its library and voice data next to its own __file__.
import espeakng_loader  # noqa: E402

_pasta_espeak = Path(espeakng_loader.__file__).parent
for _lib in _pasta_espeak.glob("libespeak-ng*.dylib"):
    if not any(Path(origem) == _lib for origem, _ in binaries):
        binaries.append((str(_lib), "espeakng_loader"))

hiddenimports += collect_submodules("mlx_lm.models")
hiddenimports += collect_submodules("engine")
hiddenimports += collect_submodules("phonemizer")
hiddenimports += collect_submodules("webview")
hiddenimports += [
    "objc", "Foundation", "AppKit", "WebKit", "Quartz", "UniformTypeIdentifiers",
    "webview.platforms.cocoa",
]

a = Analysis(
    ["fable_app.py"],
    pathex=[str(RAIZ), str(RAIZ / "renderer")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "PyQt5", "PyQt6", "torch", "pytest", "IPython"],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Fable",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch="arm64",
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Fable",
)

app = BUNDLE(
    coll,
    name="Fable.app",
    icon=str(RAIZ / "build" / "Fable.icns"),
    bundle_identifier="studio.fable.app",
    info_plist={
        "CFBundleName": "Fable",
        "CFBundleDisplayName": "Fable",
        "CFBundleShortVersionString": "0.3.1",
        "CFBundleVersion": "0.3.1",
        "CFBundleGetInfoString": "Fable — from text to video",
        "NSHighResolutionCapable": True,
        "LSMinimumSystemVersion": "14.0",
        "LSApplicationCategoryType": "public.app-category.video",
        "NSRequiresAquaSystemAppearance": False,
    },
)
