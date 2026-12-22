"""MusicSorter — Entrypoint pywebview + Microsoft Edge WebView2 (janela frameless + Explorer DnD)."""

from __future__ import annotations

import json
import os
import struct
import sys
import tempfile
import threading
import time
from typing import Any
import urllib.parse
import wave

from backend import MusicSorterBackend
from design_tokens import PALETTES


def _resource_dir() -> str:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return os.path.join(getattr(sys, "_MEIPASS"), "web")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")


def extract_dropped_paths(event: dict[str, Any], dnd_paths: list[tuple[str, str]]) -> list[str]:
    """Extrai caminhos completos de arquivos E pastas soltos do Windows Explorer no WebView2."""
    collected: list[str] = []
    seen: set[str] = set()

    def add_path(raw: str) -> None:
        if not raw:
            return
        unquoted = urllib.parse.unquote(raw)
        norm = os.path.normcase(os.path.normpath(os.path.abspath(unquoted)))
        if norm not in seen and os.path.exists(unquoted):
            seen.add(norm)
            collected.append(os.path.normpath(os.path.abspath(unquoted)))

    dt = (event or {}).get("dataTransfer") or {}
    for file_obj in dt.get("files") or []:
        if isinstance(file_obj, dict):
            full = file_obj.get("pywebviewFullPath") or file_obj.get("path") or ""
            if full:
                add_path(str(full))

    # Drena quaisquer itens restantes em _dnd_state['paths'] (ex.: pastas ou nomes com acentos)
    if dnd_paths:
        remaining = list(dnd_paths)
        dnd_paths.clear()
        for item in remaining:
            if isinstance(item, (tuple, list)) and len(item) >= 2:
                add_path(str(item[1]))

    return collected


def _bind_explorer_dnd(window: Any, backend: MusicSorterBackend) -> None:
    from webview.dom import DOMEventHandler, _dnd_state

    def on_dragover(_e: dict[str, Any]) -> None:
        return

    def on_drop(e: dict[str, Any]) -> None:
        paths = extract_dropped_paths(e, _dnd_state.get("paths", []))
        if paths:
            backend.add_paths_async(paths)

    window.dom.document.events.dragover += DOMEventHandler(on_dragover, True, False)
    window.dom.document.events.drop += DOMEventHandler(on_drop, True, False)


def _run_serve_test(port: int) -> None:
    """Modo servidor HTTP loopback local (127.0.0.1) para captura de screenshot / diagnóstico."""
    import bottle

    backend = MusicSorterBackend()
    web_dir = _resource_dir()
    app = bottle.Bottle()

    @app.get("/")
    def index() -> Any:
        return bottle.static_file("index.html", root=web_dir)

    @app.post("/api/<method>")
    def api_dispatch(method: str) -> Any:
        payload = bottle.request.json or {}
        args = payload.get("args") or []
        fn = getattr(backend, method, None)
        if fn is None or method.startswith("_"):
            bottle.response.status = 404
            return {"error": f"Unknown method: {method}"}
        res = fn(*args)
        bottle.response.content_type = "application/json"
        return json.dumps(res, ensure_ascii=False)

    @app.get("/<filepath:path>")
    def assets(filepath: str) -> Any:
        return bottle.static_file(filepath, root=web_dir)

    bottle.run(app, host="127.0.0.1", port=port, quiet=True)


def _eval_async(window: Any, script: str, timeout: float = 20.0) -> Any:
    """Aguarda a resolução de uma Promise JS via callback do pywebview.evaluate_js."""
    done = threading.Event()
    box: dict[str, Any] = {"result": None}

    def _cb(val: Any) -> None:
        if isinstance(val, str):
            try:
                box["result"] = json.loads(val)
            except Exception:
                box["result"] = val
        else:
            box["result"] = val
        done.set()

    window.evaluate_js(script, callback=_cb)
    done.wait(timeout=timeout)
    return box["result"]


def _run_verify_etapa1(window: Any, backend: MusicSorterBackend) -> None:
    """Executa bateria completa de aceite da Etapa 1 dentro da janela real WebView2."""
    report: dict[str, Any] = {}
    td = tempfile.TemporaryDirectory()
    try:
        _bind_explorer_dnd(window, backend)

        # Aguarda boot completo do JS
        for _ in range(80):
            if window.evaluate_js("Boolean(window.__appReady)"):
                break
            time.sleep(0.05)

        # 1) Teste de adição assíncrona de 120 arquivos WAV reais sem congelar a UI
        wav_dir = os.path.join(td.name, "album_120")
        os.makedirs(wav_dir, exist_ok=True)
        for i in range(1, 121):
            wpath = os.path.join(wav_dir, f"Track_{i:03d}.wav")
            with wave.open(wpath, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(8000)
                wf.writeframes(struct.pack("<h", 0) * (8000 + (i % 5) * 2000))

        window.evaluate_js("window.__bench.startFrameMonitor()")
        t_call0 = time.perf_counter()
        backend.add_paths_async([wav_dir])
        ingest_call_ms = (time.perf_counter() - t_call0) * 1000.0

        for _ in range(120):
            cnt = window.evaluate_js("window.__bench.getStateSummary().track_count")
            if cnt == 120:
                break
            time.sleep(0.05)

        frame_stats = window.evaluate_js("window.__bench.stopFrameMonitor()")
        report["async_ingest_120_files"] = {
            "api_return_ms": round(ingest_call_ms, 2),
            "loaded_tracks": window.evaluate_js("window.__bench.getStateSummary().track_count"),
            "ui_frame_stats": frame_stats,
        }

        # 2) Teste de prévia de áudio com progresso e seek
        first_id = window.evaluate_js("window.__bench.getStateSummary().track_count > 0 ? 1 : 0")
        p_play = backend.preview_toggle(first_id)
        time.sleep(0.25)
        p_mid = backend.get_preview_status()
        p_seek = backend.preview_seek(0.6)
        p_pause = backend.preview_toggle(first_id)
        p_stop = backend.preview_stop()
        report["audio_preview_progress"] = {
            "play_state": p_play["state"],
            "elapsed_before_seek_sec": p_mid["position_sec"],
            "after_seek_0_6s": p_seek["preview"]["position_sec"],
            "pause_state": p_pause["state"],
            "stop_state": p_stop["state"],
        }

        # 3) Simulação real do handler de Drop do Windows Explorer (arquivo + pasta)
        drop_extra = os.path.join(td.name, "Explorer_Drop_Song.wav")
        with wave.open(drop_extra, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(8000)
            wf.writeframes(struct.pack("<h", 0) * 16000)
        fake_drop_event = {
            "dataTransfer": {
                "files": [{"name": "Explorer_Drop_Song.wav", "pywebviewFullPath": drop_extra}]
            }
        }
        dropped_paths = extract_dropped_paths(fake_drop_event, [])
        backend.add_paths_async(dropped_paths)
        for _ in range(40):
            if window.evaluate_js("window.__bench.getStateSummary().track_count") == 121:
                break
            time.sleep(0.05)
        report["explorer_drop"] = {
            "extracted_paths": len(dropped_paths),
            "track_count_after_drop": window.evaluate_js("window.__bench.getStateSummary().track_count"),
        }

        # 4) Benchmark de Scroll Virtualizado com 550 faixas + Troca de Acabamento (< 100 ms)
        scroll_bench = _eval_async(window, "window.__bench.loadSyntheticAndMeasureScroll(550)")
        theme_bench = _eval_async(window, "window.__bench.measureThemeToggle()")
        report["virtual_scroll_550_tracks"] = scroll_bench
        report["theme_switch_with_550_tracks"] = theme_bench

        # 5) Teste de controles da janela frameless (resize, maximize, restore, minimize, restore)
        w0, h0 = window.width, window.height
        window.resize(1040, 700)
        time.sleep(0.12)
        w1, h1 = window.width, window.height
        max_res = backend.window_toggle_maximize()
        time.sleep(0.12)
        rest_res = backend.window_toggle_maximize()
        time.sleep(0.12)
        min_res = backend.window_minimize()
        time.sleep(0.12)
        window.restore()
        time.sleep(0.1)
        hwnd = backend._get_hwnd()
        report["frameless_window_controls"] = {
            "hwnd_valid": bool(hwnd and hwnd > 0),
            "initial_size": [w0, h0],
            "resized_to": [w1, h1],
            "maximize_ok": max_res.get("maximized") is True,
            "restore_ok": rest_res.get("maximized") is False,
            "minimize_ok": min_res.get("ok") is True,
        }

        print("ETAPA1_VERIFY_REPORT:" + json.dumps(report, ensure_ascii=False))
    finally:
        backend.shutdown()
        td.cleanup()
        window.destroy()


def main() -> None:
    if len(sys.argv) >= 3 and sys.argv[1] == "--serve-test":
        _run_serve_test(int(sys.argv[2]))
        return

    verify_mode = "--verify-etapa1" in sys.argv

    import webview

    backend = MusicSorterBackend()
    bg_hex = str(PALETTES[backend.theme_name]["bg"])
    index_url = os.path.join(_resource_dir(), "index.html")

    window = webview.create_window(
        title="MS-80 // MUSICSORTER",
        url=index_url,
        js_api=backend,
        width=1160,
        height=800,
        min_size=(960, 640),
        frameless=True,
        easy_drag=False,
        resizable=True,
        shadow=True,
        background_color=bg_hex,
    )
    backend.attach_window(window)
    window.events.closed += backend.shutdown

    if verify_mode:
        webview.start(_run_verify_etapa1, (window, backend), gui="edgechromium")
    else:
        window.events.loaded += lambda: _bind_explorer_dnd(window, backend)
        webview.start(gui="edgechromium")


if __name__ == "__main__":
    main()
