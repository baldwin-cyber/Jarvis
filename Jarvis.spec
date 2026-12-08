# -*- mode: python ; coding: utf-8 -*-
# Jarvis masaustu exe derleme ayarlari.
# Uygulama modulleri (server/llm/memory/safety) paketlenmez; exe yanindaki
# "app" klasorunden calisma aninda yuklenir. Boylece veritabani (app/data)
# ve statik dosyalar gecici klasore degil, kalici konuma yazilir.
#
# NOT: Uygulama modulleri excluded oldugu icin PyInstaller onlarin
# bagimliliklarini (sqlite3 gibi) otomatik bulamaz; hiddenimports ile
# elle eklenmelidir.

fastapi_mods = [
    'fastapi', 'fastapi.applications', 'fastapi.dependencies', 'fastapi.encoders',
    'fastapi.exceptions', 'fastapi.middleware', 'fastapi.middleware.cors',
    'fastapi.openapi', 'fastapi.params', 'fastapi.responses', 'fastapi.routing',
    'fastapi.security', 'fastapi.staticfiles', 'fastapi.utils', 'fastapi.datastructures',
    'fastapi.concurrency',
]

starlette_mods = [
    'starlette', 'starlette.applications', 'starlette.concurrency', 'starlette.datastructures',
    'starlette.exceptions', 'starlette.formparsers', 'starlette.middleware',
    'starlette.middleware.base', 'starlette.middleware.cors', 'starlette.middleware.errors',
    'starlette.requests', 'starlette.responses', 'starlette.routing', 'starlette.staticfiles',
    'starlette.status', 'starlette.types', 'starlette.websockets', 'starlette.convertors',
    'starlette.authentication', 'starlette.background', 'starlette.endpoints',
]

uvicorn_mods = [
    'uvicorn', 'uvicorn.logging', 'uvicorn.loops', 'uvicorn.loops.auto',
    'uvicorn.loops.asyncio', 'uvicorn.protocols', 'uvicorn.protocols.http',
    'uvicorn.protocols.http.auto', 'uvicorn.protocols.http.h11_impl',
    'uvicorn.protocols.websockets', 'uvicorn.protocols.websockets.auto',
    'uvicorn.protocols.websockets.websockets_impl', 'uvicorn.lifespan',
    'uvicorn.lifespan.on', 'uvicorn.lifespan.off', 'uvicorn.supervisors',
    'uvicorn.supervisors.statreload', 'uvicorn.server', 'uvicorn.config',
    'uvicorn.importer', 'uvicorn._types',
]

webview_mods = [
    'webview', 'webview.platforms', 'webview.platforms.edgechromium',
    'webview.platforms.mshtml', 'webview.http', 'webview.dom', 'webview.util',
    'webview.errors', 'clr_loader',
]

other_mods = [
    'pydantic', 'pydantic_core', 'pydantic.fields', 'pydantic.main',
    'pydantic.networks', 'pydantic.types', 'pydantic.deprecated',
    'pydantic.dataclasses', 'pydantic.json_schema', 'pydantic._internal',
    'httpx', 'httpcore', 'anyio', 'anyio._backends', 'anyio._core',
    'sniffio', 'certifi', 'idna', 'click', 'h11', 'typing_extensions',
    'annotated_types', 'email_validator', 'charset_normalizer',
    # stdlib C eklentileri (excluded app modullerinin bagimliligi)
    'sqlite3', '_sqlite3', '_hashlib', '_sha3', '_blake2', '_csv',
    '_json', '_ctypes', '_socket', '_ssl', '_uuid', '_datetime',
    '_decimal', '_bisect', '_random', '_functools', '_operator',
    '_collections', '_heapq', '_sre', '_abc', '_ast', '_locale',
    # gemini.py urllib kullaniyor (excluded oldugu icin elle eklenir)
    'urllib.request', 'urllib.error', 'urllib.parse', 'http.client',
    'email', 'email.parser', 'ssl', 'socket', 'base64', 'ipaddress',
    # v1.14: donanim taramasi, ekran goruntusu, model indirme
    'psutil', 'requests', 'urllib3', 'charset_normalizer', 'idna',
    'PIL', 'PIL.Image', 'PIL.ImageGrab', 'PIL.ImageFile', 'PIL.JpegImagePlugin',
    'PIL.ImageDraw', 'PIL._imaging',
] 

hidden = fastapi_mods + starlette_mods + uvicorn_mods + webview_mods + other_mods

excluded = ['server', 'llm', 'memory', 'safety', 'gemini', 'worker', 'features',
            'tkinter', 'numpy', 'pandas',
            'matplotlib', 'scipy', 'pytest', 'IPython', 'jupyter']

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
