"""Jarvis masaustu uygulamasi (tek exe).

Yapar:
  1) llama-server.exe ayaga kaldirir (model otomatik secilir)
  2) FastAPI sunucusunu baslatir (127.0.0.1:8000)
  3) arayuzu acitir (pywebview native pencere; yoksa varsayilan tarayici)

ONEMLI: Uygulama modulleri (server/llm/memory/safety) PyInstaller
paketine gomulmez; exe yanindaki "app" klasorunden dosya yolu ile
yuklenir. Boylece veritabani ve statik dosyalar exe'nin yaninda kalir
(gecici klasorde degil).
"""
import importlib.util as _ilu
import os
import subprocess
import sys
import threading
import time
import socket
import webbrowser

APP_DIR = (os.path.dirname(sys.executable) if getattr(sys, "frozen", False)
           else os.path.dirname(os.path.abspath(__file__)))
APP_PKG_DIR = os.path.join(APP_DIR, "app")
HOST = "127.0.0.1"
PORT = 8000
LLM_PORT = 8080
LOG_DIR = os.path.join(APP_DIR, "logs")


def log(msg):
    line = "[%s] %s" % (time.strftime("%H:%M:%S"), msg)
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(os.path.join(LOG_DIR, "jarvis-app.log"), "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except Exception:
        pass
    try:
        print(line)
    except Exception:
        pass


def port_open(port, host=HOST):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(1.0)
    try:
        s.connect((host, port))
        return True
    except Exception:
        return False
    finally:
        try:
            s.close()
        except Exception:
            pass


def _katalog_modul():
    """app/donanim.py modulu (model katalogu TEK kaynak)."""
    if APP_PKG_DIR not in sys.path:
        sys.path.insert(0, APP_PKG_DIR)
    try:
        import donanim
        return donanim
    except Exception:
        return None


def _ayar_oku():
    """data/model-ayar.json (aktif model kimligi + baglam penceresi)."""
    try:
        import json as _json
        yol = os.path.join(APP_DIR, "data", "model-ayar.json")
        with open(yol, "r", encoding="utf-8") as fh:
            veri = _json.load(fh)
        return veri if isinstance(veri, dict) else {}
    except Exception:
        return {}


def pick_ctx():
    """Baglam penceresi: ayar dosyasi > RAM/CPU otomatik > 16384."""
    try:
        ctx = int(_ayar_oku().get("ctx") or 0)
    except Exception:
        ctx = 0
    if ctx >= 1024:
        return ctx
    donanim = _katalog_modul()
    if donanim is not None:
        try:
            otomatik = int(donanim.baglam_onerisi())
            if otomatik >= 1024:
                return otomatik
        except Exception:
            pass
    return 16384


def _ayar_ctx_yaz(ctx):
    """Baglam degerini ayar dosyasina yazar (bir sonraki acilista hizli)."""
    try:
        import json as _json
        ayar = _ayar_oku()
        ayar["ctx"] = int(ctx)
        klasor = os.path.join(APP_DIR, "data")
        if not os.path.isdir(klasor):
            return
        with open(os.path.join(klasor, "model-ayar.json"), "w",
                  encoding="utf-8") as fh:
            _json.dump(ayar, fh, ensure_ascii=False)
    except Exception:
        pass


def pick_model():
    """Aktif modeli secer: data/model-ayar.json > varsayilan sira.

    modeller: hiz (Qwen 1.5B Q4), dengeli (Gemma 4B Q5), kalite (Gemma 4B Q8),
    hafif (Qwen 0.5B Q4).
    """
    models = os.path.join(APP_DIR, "models")
    tercih = str(_ayar_oku().get("aktif") or "").strip().lower()
    sira = []
    donanim = _katalog_modul()
    if tercih and donanim is not None:
        for k in donanim.KATALOG:
            if tercih in (str(k.get("id") or "").strip().lower(),
                          str(k.get("mg") or "").strip().lower()):
                dosya = str(k.get("dosya") or "")
                if dosya:
                    sira.append(dosya)
                break
    if tercih and not sira:
        eslesme = {
            "hiz": "Qwen2.5-1.5B-Instruct-Q4_K_M.gguf",
            "hiz-q8": "Qwen2.5-1.5B-Instruct-Q8_0.gguf",
            "dengeli": "gemma-3-4b-it-Q5_K_M.gguf",
            "kalite": "gemma-3-4b-it-Q8_0.gguf",
            "gorsel": "gemma-3-4b-it-Q4_K_M.gguf",
            "hafif": "qwen2.5-0.5b-instruct-q4_k_m.gguf",
        }
        if eslesme.get(tercih):
            sira.append(eslesme[tercih])
    sira += ["Qwen2.5-1.5B-Instruct-Q4_K_M.gguf",
             "gemma-3-4b-it-Q8_0.gguf",
             "gemma-3-4b-it-Q5_K_M.gguf",
             "gemma-3-4b-it-Q4_K_M.gguf",
             "qwen2.5-0.5b-instruct-q4_k_m.gguf"]
    for name in sira:
        p = os.path.join(models, name)
        if os.path.exists(p):
            return p
    return None


def ensure_llm():
    """llama-server calisiyorsa dokunma; degilse baslat."""
    if port_open(LLM_PORT):
        log("LLM sunucusu zaten ayakta (%d)" % LLM_PORT)
        return None
    exe = os.path.join(APP_DIR, "runtime", "llama-server.exe")
    model = pick_model()
    if not os.path.exists(exe):
        log("HATA: runtime\\llama-server.exe bulunamadi")
        return None
    if not model:
        log("HATA: models klasorunda model yok")
        return None
    ctx = pick_ctx()
    args = [exe, "-m", model, "-t", "4", "-tb", "4", "-c", str(ctx),
            "--cache-type-k", "q8_0", "--cache-type-v", "q8_0",
            "--parallel", "1", "--host", HOST, "--port", str(LLM_PORT),
            "--flash-attn", "auto",
            # Surekli batching: KV onbellegi istekler arasi korunur, boylece
            # sistem promptu + gecmis her turda yeniden degerlendirilmez.
            "--cont-batching"]
    donanim = _katalog_modul()
    if donanim is not None:
        for k in donanim.KATALOG:
            if str(k.get("dosya") or "") == os.path.basename(model):
                mm = str(k.get("mmproj") or "")
                if mm:
                    yol = os.path.join(APP_DIR, "models", mm)
                    if os.path.isfile(yol):
                        args += ["--mmproj", yol]
                break
    _ayar_ctx_yaz(ctx)
    log("LLM sunucusu baslatiliyor: " + os.path.basename(model)
        + " (baglam " + str(ctx) + ")")
    os.makedirs(LOG_DIR, exist_ok=True)
    out = open(os.path.join(LOG_DIR, "llama-server.log"), "a", encoding="utf-8")
    err = open(os.path.join(LOG_DIR, "llama-server.err.log"), "a", encoding="utf-8")
    return subprocess.Popen(args, cwd=APP_DIR, stdout=out, stderr=err,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def load_server_app():
    """app/server.py dosyasini dosya yolundan yukler."""
    if APP_PKG_DIR not in sys.path:
        sys.path.insert(0, APP_PKG_DIR)
    os.chdir(APP_PKG_DIR)
    target = os.path.join(APP_PKG_DIR, "server.py")
    if not os.path.exists(target):
        raise RuntimeError("app/server.py bulunamadi: " + target)
    spec = _ilu.spec_from_file_location("jarvis_server", target)
    if spec is None or spec.loader is None:
        raise RuntimeError("app/server.py yuklenemedi")
    mod = _ilu.module_from_spec(spec)
    sys.modules["jarvis_server"] = mod
    spec.loader.exec_module(mod)
    return mod.app


def start_api():
    import uvicorn
    app = load_server_app()
    # log_config=None: uvicorn'un dictConfig tabanli log yapilandirmasi
    # PyInstaller paketinde "Unable to configure formatter" hatasi veriyor.
    try:
        uvicorn.run(app, host=HOST, port=PORT, log_level="warning",
                    log_config=None)
    except Exception:
        import traceback
        log("API HATASI:\n" + traceback.format_exc())
        raise


def open_ui(url):
    try:
        import webview
        webview.create_window("Jarvis - Yerel Yapay Zeka Asistani", url,
                              width=1440, height=900, min_size=(1000, 700))
        webview.start()
        log("Pencere kapandi, uygulama sonlaniyor")
    except Exception as exc:
        log("Native pencere acilamadi (" + str(exc) + ") -> varsayilan tarayici")
        try:
            webbrowser.open(url)
        except Exception:
            pass
        while True:
            time.sleep(2)


def main():
    log("Jarvis baslatiliyor... (klasor: " + APP_DIR + ")")
    proc_llm = ensure_llm()
    if port_open(PORT):
        log("API sunucusu zaten ayakta, yeniden baslatilmiyor")
    else:
        err_box = []

        def _run():
            try:
                start_api()
            except Exception as exc:
                err_box.append(str(exc))
                log("API HATASI: " + str(exc))

        threading.Thread(target=_run, daemon=True).start()
        for _ in range(90):
            if port_open(PORT) or err_box:
                break
            time.sleep(1)
        if err_box:
            log("HATA: API ayaga kalkmadi -> " + err_box[0])
            if proc_llm:
                proc_llm.terminate()
            return
        if not port_open(PORT):
            log("HATA: API ayaga kalkmadi")
            if proc_llm:
                proc_llm.terminate()
            return
    url = "http://%s:%d" % (HOST, PORT)
    log("Arayuz hazir: " + url)
    time.sleep(1)
    open_ui(url)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        log("HATA: " + str(exc))
