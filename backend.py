"""Backend JS-API do MusicSorter para pywebview + WebView2 (100% assíncrono nas operações de I/O)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import ctypes
import json
import os
import sys
import threading
import time
from typing import Any, Optional

from audio_utils import (
    AUDIO_CD_LIMIT_SEC,
    DATA_CD_LIMIT_BYTES,
    SUPPORTED_EXTENSIONS,
    AudioPreviewPlayer,
    Track,
    calculate_capacity,
    export_m3u,
    export_ready_folder,
    export_tracklist_txt,
    format_duration,
    format_size_mb,
    load_config,
    load_project,
    natural_sort_key,
    read_track,
    save_config,
    save_project,
)
from downloader import (
    DownloadRequest,
    DownloadResult,
    MusicDownloader,
    get_available_engines,
)

# Códigos Win32 WM_NCLBUTTONDOWN para arrastar/redimensionar janela frameless nativamente
_WM_NCLBUTTONDOWN = 0x00A1
_HTCAPTION = 2
_HT_RESIZE_MAP: dict[str, int] = {
    "w": 10,
    "e": 11,
    "n": 12,
    "nw": 13,
    "ne": 14,
    "s": 15,
    "sw": 16,
    "se": 17,
}


def _normalize_theme(raw: object) -> str:
    val = str(raw or "field").lower()
    if val in ("xy", "blk", "black", "dark"):
        return "xy"
    return "field"


def _collect_candidate_files(paths: list[str], recursive: bool = True) -> list[str]:
    """Expande arquivos e pastas em ordem natural (executado apenas em worker thread)."""
    candidates: list[str] = []
    for raw_path in paths:
        if not raw_path:
            continue
        norm = os.path.normpath(os.path.abspath(raw_path))
        if os.path.isfile(norm):
            candidates.append(norm)
        elif os.path.isdir(norm):
            if recursive:
                for root, dirs, files in os.walk(norm):
                    dirs.sort(key=natural_sort_key)
                    for fname in sorted(files, key=natural_sort_key):
                        if os.path.splitext(fname)[1].lower() in SUPPORTED_EXTENSIONS:
                            candidates.append(os.path.join(root, fname))
            else:
                try:
                    entries = sorted(os.listdir(norm), key=natural_sort_key)
                except OSError:
                    entries = []
                for fname in entries:
                    fpath = os.path.join(norm, fname)
                    if os.path.isfile(fpath) and os.path.splitext(fname)[1].lower() in SUPPORTED_EXTENSIONS:
                        candidates.append(fpath)
    return candidates


class MusicSorterBackend:
    """API Python exposta ao frontend WebView2 via pywebview.api."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._window: Any = None
        self.config_data: dict[str, object] = load_config()
        self.theme_name: str = _normalize_theme(self.config_data.get("chassis_theme", "field"))
        self.config_data["chassis_theme"] = self.theme_name

        self.mode: str = "audio"  # "audio" | "data"
        self._next_id: int = 1
        self._items: list[tuple[int, Track]] = []
        self._preview_track_id: Optional[int] = None

        self.player = AudioPreviewPlayer()
        self.downloader = MusicDownloader()
        self._is_downloading = False
        self._is_exporting = False
        self._is_ingesting = False
        self._last_export_dir: Optional[str] = None
        self._is_maximized = False
        self._normal_bounds: Optional[tuple[int, int, int, int]] = None

        # Fila de eventos assíncronos (push via evaluate_js + fallback por polling HTTP)
        self._events_lock = threading.Lock()
        self._event_queue: list[dict[str, Any]] = []
        self._push_scheduled = False

    def attach_window(self, window: Any) -> None:
        self._window = window

    # ------------------------------------------------------------------
    # Serialização de Estado
    # ------------------------------------------------------------------
    @staticmethod
    def _serialize_item(track_id: int, track: Track) -> dict[str, Any]:
        return {
            "id": track_id,
            "path": track.path,
            "filename": track.filename,
            "stem": track.stem,
            "duration_sec": round(track.duration_sec, 3),
            "duration_str": track.duration_str,
            "size_bytes": track.size_bytes,
            "size_mb": round(track.size_mb, 2),
            "size_str": track.size_str,
            "ext": track.ext,
        }

    def _serialize_capacity_locked(self) -> dict[str, Any]:
        tracks = [t for _, t in self._items]
        stats = calculate_capacity(tracks, self.mode)
        if stats.mode == "audio":
            main_val = format_duration(stats.used)
            limit_lbl = f"/ {format_duration(AUDIO_CD_LIMIT_SEC)} MIN"
            secondary_lbl = format_size_mb(stats.total_size_bytes)
            if stats.status_level == "over":
                over_str = format_duration(stats.overflow)
                word = "FAIXA" if stats.overflow_tracks_count == 1 else "FAIXAS"
                rem_text = f"EXCEDEU {over_str} · {stats.overflow_tracks_count} {word}"
            else:
                rem_text = f"LIVRE {format_duration(stats.remaining)}"
        else:
            main_val = format_size_mb(int(stats.used)).replace(" MB", "")
            limit_lbl = f"/ {format_size_mb(DATA_CD_LIMIT_BYTES)}"
            secondary_lbl = f"{format_duration(stats.total_duration_sec)} MIN"
            if stats.status_level == "over":
                over_str = format_size_mb(int(stats.overflow))
                word = "FAIXA" if stats.overflow_tracks_count == 1 else "FAIXAS"
                rem_text = f"EXCEDEU {over_str} · {stats.overflow_tracks_count} {word}"
            else:
                rem_text = f"LIVRE {format_size_mb(int(stats.remaining))}"

        return {
            "mode": stats.mode,
            "used": stats.used,
            "limit": stats.limit,
            "percent": round(stats.percent, 3),
            "remaining": stats.remaining,
            "overflow": stats.overflow,
            "status_level": stats.status_level,
            "overflow_first_index": stats.overflow_first_index,
            "overflow_tracks_count": stats.overflow_tracks_count,
            "total_duration_sec": stats.total_duration_sec,
            "total_size_bytes": stats.total_size_bytes,
            "track_count": stats.track_count,
            "main_value": main_val,
            "limit_label": limit_lbl,
            "secondary_label": secondary_lbl,
            "remaining_text": rem_text,
        }

    # ------------------------------------------------------------------
    # Eventos Assíncronos (Worker -> UI)
    # ------------------------------------------------------------------
    def _emit(self, event_type: str, payload: dict[str, Any]) -> None:
        event = {"type": event_type, "payload": payload}
        should_push = False
        with self._events_lock:
            self._event_queue.append(event)
            if self._window is not None and not self._push_scheduled:
                self._push_scheduled = True
                should_push = True

        if should_push:
            threading.Thread(target=self._flush_events_to_webview, daemon=True).start()

    def _flush_events_to_webview(self) -> None:
        time.sleep(0.012)  # Agrupa micro-eventos em janelas de ~12ms
        with self._events_lock:
            if not self._event_queue or self._window is None:
                self._push_scheduled = False
                return
            batch = list(self._event_queue)
            self._event_queue.clear()
            self._push_scheduled = False

        try:
            encoded = json.dumps(batch, ensure_ascii=False)
            js_code = f"window.__onBackendEvents && window.__onBackendEvents({encoded});"
            run_js = getattr(self._window, "run_js", None)
            if callable(run_js):
                run_js(js_code)
            else:
                self._window.evaluate_js(js_code)
        except Exception:
            # Se a janela ainda não terminou o load, devolve para a fila
            with self._events_lock:
                self._event_queue = batch + self._event_queue

    def poll_events(self) -> list[dict[str, Any]]:
        """Drena eventos pendentes (usado no modo servidor de teste ou fallback)."""
        with self._events_lock:
            batch = list(self._event_queue)
            self._event_queue.clear()
            return batch

    # ------------------------------------------------------------------
    # Inicialização e Preferências
    # ------------------------------------------------------------------
    def get_initial_state(self) -> dict[str, Any]:
        with self._lock:
            tracks_out = [self._serialize_item(tid, trk) for tid, trk in self._items]
            cap = self._serialize_capacity_locked()
            cfg = dict(self.config_data)

        # Verifica engines em background para não atrasar o boot da UI
        threading.Thread(target=self._probe_engines_worker, daemon=True).start()

        return {
            "theme": self.theme_name,
            "mode": self.mode,
            "config": {
                "download_dir": str(
                    cfg.get(
                        "download_dir",
                        os.path.join(os.path.expanduser("~"), "Music", "MusicSorter_Downloads"),
                    )
                ),
                "download_format": str(cfg.get("download_format", "mp3")),
                "download_bitrate": str(cfg.get("download_bitrate", "320k")),
                "download_engine": "yt-dlp" if str(cfg.get("download_engine", "auto")) == "yt-dlp" else "auto",
                "auto_add_downloaded": bool(cfg.get("auto_add_downloaded", True)),
                "chassis_theme": self.theme_name,
            },
            "tracks": tracks_out,
            "capacity": cap,
            "preview": self.get_preview_status(),
            "last_export_dir": self._last_export_dir,
        }

    def _probe_engines_worker(self) -> None:
        engines = get_available_engines()
        self._emit("engines_status", engines)

    def set_theme(self, theme_name: str) -> dict[str, Any]:
        """Persiste o tema em background sem bloquear a troca CSS instantânea."""
        norm = _normalize_theme(theme_name)
        self.theme_name = norm
        self.config_data["chassis_theme"] = norm
        cfg_copy = dict(self.config_data)
        threading.Thread(target=save_config, args=(cfg_copy,), daemon=True).start()
        return {"theme": norm}

    def set_mode(self, mode: str) -> dict[str, Any]:
        with self._lock:
            self.mode = "data" if mode == "data" else "audio"
            cap = self._serialize_capacity_locked()
        return {"mode": self.mode, "capacity": cap}

    def update_preferences(self, prefs: dict[str, Any]) -> dict[str, Any]:
        for key in ("download_format", "download_bitrate", "download_engine", "auto_add_downloaded", "download_dir"):
            if key in prefs:
                self.config_data[key] = prefs[key]
        if "chassis_theme" in prefs:
            self.theme_name = _normalize_theme(prefs["chassis_theme"])
            self.config_data["chassis_theme"] = self.theme_name
        cfg_copy = dict(self.config_data)
        threading.Thread(target=save_config, args=(cfg_copy,), daemon=True).start()
        return {"ok": True}

    # ------------------------------------------------------------------
    # Ingestão Assíncrona de Faixas (Nunca bloqueia a UI thread!)
    # ------------------------------------------------------------------
    def add_paths_async(self, paths: list[str], replace: bool = False) -> dict[str, Any]:
        """Inicia leitura de arquivos/pastas em worker thread e retorna imediatamente (< 3 ms)."""
        clean_paths = [str(p) for p in (paths or []) if p]
        if not clean_paths:
            return {"started": False, "reason": "empty"}

        if replace:
            with self._lock:
                self.player.stop()
                self._preview_track_id = None
                self._items.clear()

        threading.Thread(
            target=self._ingest_worker,
            args=(clean_paths, replace),
            daemon=True,
        ).start()
        return {"started": True, "input_count": len(clean_paths)}

    def _ingest_worker(self, paths: list[str], replaced: bool = False) -> None:
        self._is_ingesting = True
        try:
            self._emit("ingest_started", {"replaced": replaced})
            candidates = _collect_candidate_files(paths, recursive=True)
            total = len(candidates)
            if total == 0:
                with self._lock:
                    cap = self._serialize_capacity_locked()
                self._emit(
                    "ingest_done",
                    {"added": 0, "skipped": len(paths), "capacity": cap},
                )
                return

            added = 0
            skipped = 0
            batch_size = 30

            with ThreadPoolExecutor(max_workers=4) as pool:
                for start in range(0, total, batch_size):
                    chunk = candidates[start : start + batch_size]
                    parsed_list = list(pool.map(read_track, chunk))
                    new_serialized: list[dict[str, Any]] = []

                    with self._lock:
                        for trk in parsed_list:
                            if trk is None:
                                skipped += 1
                            else:
                                tid = self._next_id
                                self._next_id += 1
                                self._items.append((tid, trk))
                                new_serialized.append(self._serialize_item(tid, trk))
                                added += 1
                        cap = self._serialize_capacity_locked()

                    done_now = min(total, start + len(chunk))
                    if new_serialized:
                        self._emit(
                            "tracks_batch",
                            {
                                "tracks": new_serialized,
                                "capacity": cap,
                                "done": done_now,
                                "total": total,
                            },
                        )

            with self._lock:
                final_cap = self._serialize_capacity_locked()
            self._emit(
                "ingest_done",
                {"added": added, "skipped": skipped, "capacity": final_cap},
            )
        finally:
            self._is_ingesting = False

    def pick_add_files(self) -> dict[str, Any]:
        if self._window is None:
            return {"started": False}
        import webview

        dlg_type = getattr(getattr(webview, "FileDialog", None), "OPEN", getattr(webview, "OPEN_DIALOG", 10))
        file_types = (
            "Arquivos de áudio (*.mp3;*.wav;*.flac;*.wma;*.m4a)",
            "Todos os arquivos (*.*)",
        )
        selected = self._window.create_file_dialog(dlg_type, allow_multiple=True, file_types=file_types)
        if not selected:
            return {"started": False}
        return self.add_paths_async(list(selected))

    def pick_add_folder(self) -> dict[str, Any]:
        if self._window is None:
            return {"started": False}
        import webview

        dlg_type = getattr(getattr(webview, "FileDialog", None), "FOLDER", getattr(webview, "FOLDER_DIALOG", 20))
        selected = self._window.create_file_dialog(dlg_type)
        if not selected:
            return {"started": False}
        folders = [selected] if isinstance(selected, str) else list(selected)
        return self.add_paths_async(folders)

    # ------------------------------------------------------------------
    # Operações de Lista (O(1) / Sem Reenvio da Lista Completa)
    # ------------------------------------------------------------------
    def move_track(self, src_idx: int, dst_idx: int) -> dict[str, Any]:
        with self._lock:
            n = len(self._items)
            src = int(src_idx)
            dst = int(dst_idx)
            if src == dst or not (0 <= src < n) or not (0 <= dst < n):
                return {"moved": False, "capacity": self._serialize_capacity_locked()}
            item = self._items.pop(src)
            self._items.insert(dst, item)
            cap = self._serialize_capacity_locked()
            filename = item[1].filename
        return {
            "moved": True,
            "src_idx": src,
            "dst_idx": dst,
            "filename": filename,
            "capacity": cap,
        }

    def remove_track(self, track_id: int) -> dict[str, Any]:
        target_id = int(track_id)
        removed_name = ""
        with self._lock:
            idx = next((i for i, (tid, _) in enumerate(self._items) if tid == target_id), None)
            if idx is None:
                return {"removed": False, "capacity": self._serialize_capacity_locked()}
            tid, trk = self._items.pop(idx)
            removed_name = trk.filename
            if self._preview_track_id == tid or (
                self.player.current_path
                and os.path.normcase(self.player.current_path) == os.path.normcase(trk.path)
            ):
                self.player.stop()
                self._preview_track_id = None
            cap = self._serialize_capacity_locked()
        return {
            "removed": True,
            "removed_id": target_id,
            "filename": removed_name,
            "capacity": cap,
            "preview": self.get_preview_status(),
        }

    def clear_tracks(self) -> dict[str, Any]:
        with self._lock:
            self.player.stop()
            self._preview_track_id = None
            self._items.clear()
            cap = self._serialize_capacity_locked()
        return {"cleared": True, "capacity": cap, "preview": self.get_preview_status()}

    # ------------------------------------------------------------------
    # Prévia de Áudio Inline com Progresso e Seek
    # ------------------------------------------------------------------
    def preview_toggle(self, track_id: int) -> dict[str, Any]:
        target_id = int(track_id)
        with self._lock:
            found = next(((tid, trk) for tid, trk in self._items if tid == target_id), None)
        if found is None:
            return {"state": "error", "message": "Faixa não encontrada.", "preview": self.get_preview_status()}

        tid, trk = found
        state, msg = self.player.play_or_toggle(trk.path, duration_sec=trk.duration_sec)
        if state in ("playing", "paused"):
            self._preview_track_id = tid
        else:
            self._preview_track_id = None
        return {"state": state, "message": msg, "preview": self.get_preview_status()}

    def preview_seek(self, position_sec: float) -> dict[str, Any]:
        state, msg = self.player.seek(float(position_sec))
        return {"state": state, "message": msg, "preview": self.get_preview_status()}

    def preview_stop(self) -> dict[str, Any]:
        self.player.stop()
        self._preview_track_id = None
        return {"state": "stopped", "preview": self.get_preview_status()}

    def get_preview_status(self) -> dict[str, Any]:
        if self.player.state == "playing" and not self.player.is_playing():
            self.player.stop()
            self._preview_track_id = None

        state = self.player.state
        if state == "stopped" or self._preview_track_id is None:
            return {
                "state": "stopped",
                "track_id": None,
                "filename": "",
                "position_sec": 0.0,
                "position_str": "00:00",
                "duration_sec": 0.0,
                "duration_str": "00:00",
                "progress": 0.0,
            }

        pos = self.player.get_position_sec()
        dur = max(0.0, self.player.duration_sec)
        ratio = min(1.0, max(0.0, pos / dur)) if dur > 0 else 0.0
        fname = os.path.basename(self.player.current_path or "")
        return {
            "state": state,
            "track_id": self._preview_track_id,
            "filename": fname,
            "position_sec": round(pos, 2),
            "position_str": format_duration(pos),
            "duration_sec": round(dur, 2),
            "duration_str": format_duration(dur),
            "progress": round(ratio, 4),
        }

    # ------------------------------------------------------------------
    # Download Integrado (spotdl / yt-dlp)
    # ------------------------------------------------------------------
    def _get_download_dir(self) -> str:
        return str(
            self.config_data.get(
                "download_dir",
                os.path.join(os.path.expanduser("~"), "Music", "MusicSorter_Downloads"),
            )
        )

    def pick_download_dir(self) -> dict[str, Any]:
        if self._window is None:
            return {"changed": False, "path": self._get_download_dir()}
        import webview

        dlg_type = getattr(getattr(webview, "FileDialog", None), "FOLDER", getattr(webview, "FOLDER_DIALOG", 20))
        selected = self._window.create_file_dialog(dlg_type, directory=self._get_download_dir())
        if not selected:
            return {"changed": False, "path": self._get_download_dir()}
        chosen = selected if isinstance(selected, str) else selected[0]
        norm = os.path.normpath(os.path.abspath(chosen))
        self.config_data["download_dir"] = norm
        cfg_copy = dict(self.config_data)
        threading.Thread(target=save_config, args=(cfg_copy,), daemon=True).start()
        return {"changed": True, "path": norm}

    def start_download(
        self,
        query: str,
        audio_format: str = "mp3",
        bitrate: str = "320k",
        engine: str = "auto",
        auto_add: bool = True,
    ) -> dict[str, Any]:
        if self._is_downloading:
            return {"started": False, "message": "Um download já está em andamento."}

        cleaned = (query or "").strip()
        if not cleaned:
            return {"started": False, "message": "Cole um link do Spotify/YouTube ou digite o nome da música."}

        self.update_preferences(
            {
                "download_format": audio_format,
                "download_bitrate": bitrate,
                "download_engine": engine,
                "auto_add_downloaded": bool(auto_add),
            }
        )

        req = DownloadRequest(
            query=cleaned,
            output_dir=self._get_download_dir(),
            audio_format=audio_format,
            bitrate=bitrate,
            engine="yt-dlp" if engine == "yt-dlp" else "auto",
        )
        self._is_downloading = True

        def worker() -> None:
            try:
                result: DownloadResult = self.downloader.download(
                    req,
                    on_log=lambda line: self._emit("download_log", {"line": line}),
                    on_progress=lambda done, total, summary: self._emit(
                        "download_progress",
                        {"done": done, "total": total, "summary": summary},
                    ),
                )
            finally:
                self._is_downloading = False

            self._emit(
                "download_finished",
                {
                    "success": result.success,
                    "cancelled": result.cancelled,
                    "files": result.files,
                    "message": result.message,
                    "auto_add": bool(auto_add),
                    "download_dir": req.output_dir,
                },
            )
            if result.success and auto_add and result.files:
                self._ingest_worker(result.files, replaced=False)

        threading.Thread(target=worker, daemon=True).start()
        return {"started": True, "output_dir": req.output_dir}

    def cancel_download(self) -> dict[str, Any]:
        if self._is_downloading:
            self.downloader.cancel()
            return {"cancelling": True}
        return {"cancelling": False}

    # ------------------------------------------------------------------
    # Exportação e Persistência (.json / .txt / .m3u / Pasta CDBurnerXP)
    # ------------------------------------------------------------------
    def export_ready_folder_dialog(self) -> dict[str, Any]:
        with self._lock:
            if not self._items:
                return {"started": False, "message": "Adicione pelo menos uma música antes de exportar."}
            if self._is_exporting:
                return {"started": False, "message": "Uma exportação já está em andamento..."}
            tracks_snapshot = [t for _, t in self._items]

        if self._window is None:
            return {"started": False, "message": "Janela indisponível."}
        import webview

        dlg_type = getattr(getattr(webview, "FileDialog", None), "FOLDER", getattr(webview, "FOLDER_DIALOG", 20))
        selected = self._window.create_file_dialog(dlg_type)
        if not selected:
            return {"started": False, "cancelled": True}
        dest_dir = selected if isinstance(selected, str) else selected[0]
        return self.export_ready_folder_to_path(dest_dir, tracks_snapshot)

    def export_ready_folder_to_path(
        self,
        dest_dir: str,
        tracks_snapshot: Optional[list[Track]] = None,
    ) -> dict[str, Any]:
        with self._lock:
            snapshot = tracks_snapshot if tracks_snapshot is not None else [t for _, t in self._items]
            if not snapshot:
                return {"started": False, "message": "Adicione pelo menos uma música antes de exportar."}
            self.player.stop()
            self._preview_track_id = None
            self._is_exporting = True

        def progress(done: int, total: int, name: str) -> None:
            self._emit("export_progress", {"done": done, "total": total, "name": name})

        def worker() -> None:
            try:
                res = export_ready_folder(snapshot, dest_dir, progress_cb=progress)
                self._last_export_dir = res.dest_dir
                self._emit(
                    "export_finished",
                    {
                        "ok": True,
                        "copied_count": res.copied_count,
                        "missing_count": len(res.missing_paths),
                        "dest_dir": res.dest_dir,
                    },
                )
            except Exception as exc:
                self._emit("export_finished", {"ok": False, "error": str(exc)})
            finally:
                self._is_exporting = False

        threading.Thread(target=worker, daemon=True).start()
        return {"started": True, "dest_dir": dest_dir, "preview": self.get_preview_status()}

    def open_last_export_dir(self) -> dict[str, Any]:
        if self._last_export_dir and os.path.isdir(self._last_export_dir):
            try:
                os.startfile(self._last_export_dir)  # type: ignore[attr-defined]
                return {"ok": True}
            except Exception as exc:
                return {"ok": False, "message": f"Não foi possível abrir a pasta: {exc}"}
        return {"ok": False, "message": "Nenhuma pasta exportada recente."}

    def export_m3u_dialog(self) -> dict[str, Any]:
        with self._lock:
            tracks = [t for _, t in self._items]
        if not tracks:
            return {"ok": False, "message": "Adicione pelo menos uma música antes de exportar .m3u."}
        if self._window is None:
            return {"ok": False, "message": "Janela indisponível."}
        import webview

        dlg_type = getattr(getattr(webview, "FileDialog", None), "SAVE", getattr(webview, "SAVE_DIALOG", 30))
        selected = self._window.create_file_dialog(
            dlg_type,
            save_filename="playlist_cd.m3u",
            file_types=("Playlist M3U (*.m3u)", "Todos os arquivos (*.*)"),
        )
        if not selected:
            return {"ok": False, "cancelled": True}
        out_path = selected if isinstance(selected, str) else selected[0]
        try:
            count = export_m3u(tracks, out_path)
            return {"ok": True, "count": count, "path": out_path}
        except Exception as exc:
            return {"ok": False, "message": f"Erro ao exportar .m3u: {exc}"}

    def export_txt_dialog(self) -> dict[str, Any]:
        with self._lock:
            tracks = [t for _, t in self._items]
            mode = self.mode
        if not tracks:
            return {"ok": False, "message": "Adicione pelo menos uma música antes de exportar .txt."}
        if self._window is None:
            return {"ok": False, "message": "Janela indisponível."}
        import webview

        dlg_type = getattr(getattr(webview, "FileDialog", None), "SAVE", getattr(webview, "SAVE_DIALOG", 30))
        selected = self._window.create_file_dialog(
            dlg_type,
            save_filename="tracklist_cd.txt",
            file_types=("Texto (*.txt)", "Todos os arquivos (*.*)"),
        )
        if not selected:
            return {"ok": False, "cancelled": True}
        out_path = selected if isinstance(selected, str) else selected[0]
        try:
            count = export_tracklist_txt(tracks, out_path, mode)
            return {"ok": True, "count": count, "path": out_path}
        except Exception as exc:
            return {"ok": False, "message": f"Erro ao exportar .txt: {exc}"}

    def save_project_dialog(self) -> dict[str, Any]:
        with self._lock:
            tracks = [t for _, t in self._items]
            mode = self.mode
        if self._window is None:
            return {"ok": False, "message": "Janela indisponível."}
        import webview

        dlg_type = getattr(getattr(webview, "FileDialog", None), "SAVE", getattr(webview, "SAVE_DIALOG", 30))
        selected = self._window.create_file_dialog(
            dlg_type,
            save_filename="projeto_cd.json",
            file_types=("Projeto MusicSorter (*.json)", "Todos os arquivos (*.*)"),
        )
        if not selected:
            return {"ok": False, "cancelled": True}
        out_path = selected if isinstance(selected, str) else selected[0]
        try:
            save_project(tracks, mode, out_path)
            return {"ok": True, "path": out_path}
        except Exception as exc:
            return {"ok": False, "message": f"Erro ao salvar projeto: {exc}"}

    def open_project_dialog(self) -> dict[str, Any]:
        if self._window is None:
            return {"started": False}
        import webview

        dlg_type = getattr(getattr(webview, "FileDialog", None), "OPEN", getattr(webview, "OPEN_DIALOG", 10))
        selected = self._window.create_file_dialog(
            dlg_type,
            allow_multiple=False,
            file_types=("Projeto MusicSorter (*.json)", "Todos os arquivos (*.*)"),
        )
        if not selected:
            return {"started": False, "cancelled": True}
        in_path = selected if isinstance(selected, str) else selected[0]
        return self.load_project_from_path_async(in_path)

    def load_project_from_path_async(self, in_path: str) -> dict[str, Any]:
        def worker() -> None:
            try:
                mode, tracks, missing = load_project(in_path)
            except Exception as exc:
                self._emit("project_loaded", {"ok": False, "error": str(exc)})
                return

            with self._lock:
                self.player.stop()
                self._preview_track_id = None
                self._items.clear()
                self.mode = mode
                serialized: list[dict[str, Any]] = []
                for trk in tracks:
                    tid = self._next_id
                    self._next_id += 1
                    self._items.append((tid, trk))
                    serialized.append(self._serialize_item(tid, trk))
                cap = self._serialize_capacity_locked()

            self._emit(
                "project_loaded",
                {
                    "ok": True,
                    "path": in_path,
                    "filename": os.path.basename(in_path),
                    "mode": mode,
                    "tracks": serialized,
                    "missing_count": len(missing),
                    "capacity": cap,
                },
            )

        threading.Thread(target=worker, daemon=True).start()
        return {"started": True, "path": in_path}

    # ------------------------------------------------------------------
    # Janela Frameless (Arrastar, Redimensionar 8 Bordas, Min/Max/Fechar)
    # ------------------------------------------------------------------
    def _get_winforms_form(self) -> Any:
        if self._window is None:
            return None
        try:
            from webview.platforms import winforms as wf

            uid = getattr(self._window, "uid", "master")
            return wf.BrowserView.instances.get(uid)
        except Exception:
            return None

    def _get_hwnd(self) -> Optional[int]:
        form = self._get_winforms_form()
        if form is not None:
            try:
                return int(form.Handle.ToInt32())
            except Exception:
                pass
        return None

    def window_start_drag(self) -> dict[str, Any]:
        """Inicia arraste nativo do Windows (Aero Snap + multi-monitor fluido)."""
        if sys.platform.startswith("win"):
            hwnd = self._get_hwnd()
            if hwnd:
                ctypes.windll.user32.ReleaseCapture()
                ctypes.windll.user32.PostMessageW(hwnd, _WM_NCLBUTTONDOWN, _HTCAPTION, 0)
                return {"ok": True}
        return {"ok": False}

    def window_start_resize(self, edge: str) -> dict[str, Any]:
        """Inicia redimensionamento nativo Win32 em qualquer uma das 8 bordas/cantos."""
        if self._is_maximized:
            return {"ok": False, "maximized": True}
        ht = _HT_RESIZE_MAP.get((edge or "").lower())
        if ht and sys.platform.startswith("win"):
            hwnd = self._get_hwnd()
            if hwnd:
                ctypes.windll.user32.ReleaseCapture()
                ctypes.windll.user32.PostMessageW(hwnd, _WM_NCLBUTTONDOWN, ht, 0)
                return {"ok": True}
        return {"ok": False}

    def window_minimize(self) -> dict[str, Any]:
        if self._window is not None:
            self._window.minimize()
            return {"ok": True}
        return {"ok": False}

    def window_toggle_maximize(self) -> dict[str, Any]:
        if self._window is None:
            return {"ok": False, "maximized": False}

        form = self._get_winforms_form()
        if not self._is_maximized:
            if form is not None:
                try:
                    import System.Windows.Forms as WinForms  # type: ignore[import-not-found]

                    wa = WinForms.Screen.FromControl(form).WorkingArea
                    self._normal_bounds = (form.Left, form.Top, form.Width, form.Height)
                    form.MaximizedBounds = wa
                except Exception:
                    pass
            self._window.maximize()
            self._is_maximized = True
        else:
            self._window.restore()
            self._is_maximized = False
        return {"ok": True, "maximized": self._is_maximized}

    def window_close(self) -> dict[str, Any]:
        self.shutdown()
        if self._window is not None:
            threading.Timer(0.02, self._window.destroy).start()
        return {"ok": True}

    def shutdown(self) -> None:
        if self._is_downloading:
            self.downloader.cancel()
        self.player.cleanup()
        save_config(dict(self.config_data))

    # ------------------------------------------------------------------
    # Utilitário de Benchmark para Etapa 1 (500+ faixas virtuais)
    # ------------------------------------------------------------------
    def load_synthetic_tracks_for_benchmark(self, count: int = 550) -> dict[str, Any]:
        """Carrega N faixas sintéticas em memória para benchmark de virtualização e tema."""
        n = max(1, int(count))
        serialized: list[dict[str, Any]] = []
        with self._lock:
            self.player.stop()
            self._preview_track_id = None
            self._items.clear()
            for i in range(1, n + 1):
                dur = 180.0 + (i % 95)
                sz = 4_200_000 + (i % 40) * 100_000
                fname = f"Track_{i:03d}_Field_Session.mp3"
                trk = Track(
                    path=f"C:\\Benchmark\\{fname}",
                    filename=fname,
                    duration_sec=dur,
                    size_bytes=sz,
                    ext=".mp3",
                )
                tid = self._next_id
                self._next_id += 1
                self._items.append((tid, trk))
                serialized.append(self._serialize_item(tid, trk))
            cap = self._serialize_capacity_locked()
        return {"tracks": serialized, "capacity": cap}
