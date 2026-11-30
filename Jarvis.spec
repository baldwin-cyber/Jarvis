# -*- mode: python ; coding: utf-8 -*-
# Jarvis masaustu exe derleme ayarlari.
# Uygulama modulleri (server/llm/memory/safety) paketlenmez; exe yanindaki
# "app" klasorunden calisma aninda yuklenir. Boylece veritabani (app/data)
# ve statik dosyalar gecici klasore degil, kalici konuma yazilir.

hidden = [
    'fastapi', 'starlette', 'pydantic', 'pydantic_core', 'httpx', 'anyio',
    'uvicorn', 'uvicorn.logging', 'uvicorn.loops', 'uvicorn.loops.auto',
    'uvicorn.loops.asyncio', 'uvicorn.protocols', 'uvicorn.protocols.http',
    'uvicorn.protocols.http.auto', 'uvicorn.protocols.http.h11_impl',
    'uvicorn.protocols.websockets', 'uvicorn.protocols.websockets.auto',
    'uvicorn.protocols.websockets.websockets_impl', 'uvicorn.lifespan',
    'uvicorn.lifespan.on', 'uvicorn.lifespan.off', 'uvicorn.supervisors',
    'uvicorn.supervisors.statreload', 'uvicorn.server',
    'webview', 'webview.platforms.edgechromium', 'webview.platforms.mshtml',
    'clr_loader',
]

excluded = ['server', 'llm', 'memory', 'safety', 'tkinter', 'numpy', 'pandas']

a = Analysis(
    ['desktop_main.py'],
    pathex=[],
    binaries=[],
    datas=[('app/static', 'app/static')],
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excluded,
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Jarvis',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['assets/jarvis.ico'],
)
