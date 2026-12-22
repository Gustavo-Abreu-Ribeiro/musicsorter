"""Utilitários de áudio, cálculo de capacidade de CD-R, prévia inline e exportação."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import json
import os
import re
import shutil
import subprocess
import tempfile
from typing import Callable, Optional
import wave

import mutagen

SUPPORTED_EXTENSIONS: set[str] = {".mp3", ".wav", ".flac", ".wma", ".m4a"}
AUDIO_CD_LIMIT_SEC: float = 4800.0  # 80 minutos
DATA_CD_LIMIT_BYTES: int = 734_003_200  # 700 MiB (700 * 1024 * 1024)
CONFIG_PATH: str = os.path.join(os.path.expanduser("~"), ".musicsorter_config.json")

_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_NATURAL_SPLIT_RE = re.compile(r"(\d+)")
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def format_duration(seconds: float) -> str:
    """Formata segundos totais como MM:SS sem quebrar em horas (ex.: 80:00, 102:05)."""
    total = int(round(max(0.0, seconds)))
    minutes, secs = divmod(total, 60)
    return f"{minutes:02d}:{secs:02d}"


def format_size_mb(size_bytes: int) -> str:
    """Formata tamanho em bytes como MB (base 1024) com 1 casa decimal."""
    mb = max(0, size_bytes) / (1024 * 1024)
    return f"{mb:.1f} MB"


def natural_sort_key(text: str) -> list[object]:
    """Chave de ordenação natural (ex.: 'faixa 2' antes de 'faixa 10')."""
    parts = _NATURAL_SPLIT_RE.split(text.lower())
    return [int(part) if part.isdigit() else part for part in parts]


def sanitize_filename(name: str) -> str:
    """Remove ou substitui caracteres inválidos para nomes de arquivo no Windows."""
    cleaned = _INVALID_FILENAME_CHARS.sub("_", name).strip(" .")
    return cleaned or "musica"


@dataclass
class Track:
    """Metadados leves de uma faixa mantidos em memória (sem duplicar áudio)."""

    path: str
    filename: str
    duration_sec: float
    size_bytes: int
    ext: str

    @property
    def stem(self) -> str:
        return os.path.splitext(self.filename)[0]

    @property
    def duration_str(self) -> str:
        return format_duration(self.duration_sec)

    @property
    def size_mb(self) -> float:
        return self.size_bytes / (1024 * 1024)

    @property
    def size_str(self) -> str:
        return format_size_mb(self.size_bytes)

    @property
    def exists(self) -> bool:
        return os.path.isfile(self.path)


@dataclass
class CapacityStats:
    """Estatísticas de ocupação e estouro de capacidade do CD-R."""

    mode: str  # "audio" | "data"
    used: float
    limit: float
    percent: float
    remaining: float
    overflow: float
    status_level: str  # "ok" | "warn" | "over"
    overflow_first_index: Optional[int]
    overflow_tracks_count: int
    total_duration_sec: float
    total_size_bytes: int
    track_count: int


@dataclass
class ExportResult:
    """Resultado da exportação para pasta pronta para o CDBurnerXP."""

    copied_count: int
    missing_paths: list[str]
    dest_dir: str


def _read_wav_duration_fallback(path: str) -> Optional[float]:
    try:
        with wave.open(path, "rb") as wav_file:
            framerate = wav_file.getframerate()
            if framerate > 0:
                return wav_file.getnframes() / float(framerate)
    except Exception:
        return None
    return None


def read_track(path: str) -> Optional[Track]:
    """Lê duração e tamanho direto do disco usando mutagen (com fallback para WAV)."""
    if not path:
        return None
    norm_path = os.path.normpath(os.path.abspath(path))
    if not os.path.isfile(norm_path):
        return None

    filename = os.path.basename(norm_path)
    ext = os.path.splitext(filename)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        return None

    try:
        size_bytes = os.path.getsize(norm_path)
    except OSError:
        return None

    duration_sec: Optional[float] = None
    try:
        audio = mutagen.File(norm_path)
        if audio is not None and getattr(audio, "info", None) is not None:
            length = getattr(audio.info, "length", None)
            if length is not None and float(length) >= 0:
                duration_sec = float(length)
    except Exception:
        duration_sec = None

    if duration_sec is None and ext == ".wav":
        duration_sec = _read_wav_duration_fallback(norm_path)

    if duration_sec is None:
        return None

    return Track(
        path=norm_path,
        filename=filename,
        duration_sec=duration_sec,
        size_bytes=size_bytes,
        ext=ext,
    )


def scan_paths(paths: list[str], recursive: bool = True) -> tuple[list[Track], list[str]]:
    """Varre arquivos e pastas em ordem natural e retorna (faixas válidas, ignorados)."""
    candidate_files: list[str] = []

    for raw_path in paths:
        if not raw_path:
            continue
        norm = os.path.normpath(os.path.abspath(raw_path))
        if os.path.isfile(norm):
            candidate_files.append(norm)
        elif os.path.isdir(norm):
            if recursive:
                for root, dirs, files in os.walk(norm):
                    dirs.sort(key=natural_sort_key)
                    for fname in sorted(files, key=natural_sort_key):
                        fpath = os.path.join(root, fname)
                        if os.path.splitext(fname)[1].lower() in SUPPORTED_EXTENSIONS:
                            candidate_files.append(fpath)
            else:
                for fname in sorted(os.listdir(norm), key=natural_sort_key):
                    fpath = os.path.join(norm, fname)
                    if (
                        os.path.isfile(fpath)
                        and os.path.splitext(fname)[1].lower() in SUPPORTED_EXTENSIONS
                    ):
                        candidate_files.append(fpath)

    tracks: list[Track] = []
    skipped: list[str] = []
    for fpath in candidate_files:
        track = read_track(fpath)
        if track is None:
            skipped.append(fpath)
        else:
            tracks.append(track)

    return tracks, skipped


def calculate_capacity(tracks: list[Track], mode: str) -> CapacityStats:
    """Calcula uso, percentual, sobra/excesso e índice inicial de estouro."""
    normalized_mode = "data" if mode == "data" else "audio"
    limit = float(DATA_CD_LIMIT_BYTES) if normalized_mode == "data" else AUDIO_CD_LIMIT_SEC

    total_duration = 0.0
    total_size = 0
    cumulative = 0.0
    overflow_first_index: Optional[int] = None

    for idx, track in enumerate(tracks):
        total_duration += track.duration_sec
        total_size += track.size_bytes
        cumulative += float(track.size_bytes) if normalized_mode == "data" else track.duration_sec
        if overflow_first_index is None and cumulative > limit:
            overflow_first_index = idx

    used = float(total_size) if normalized_mode == "data" else total_duration
    percent = (used / limit * 100.0) if limit > 0 else 0.0

    if used > limit:
        remaining = 0.0
        overflow = used - limit
        status_level = "over"
        overflow_tracks_count = len(tracks) - (overflow_first_index or 0)
    elif percent >= 85.0:
        remaining = max(0.0, limit - used)
        overflow = 0.0
        status_level = "warn"
        overflow_tracks_count = 0
    else:
        remaining = max(0.0, limit - used)
        overflow = 0.0
        status_level = "ok"
        overflow_tracks_count = 0

    return CapacityStats(
        mode=normalized_mode,
        used=used,
        limit=limit,
        percent=percent,
        remaining=remaining,
        overflow=overflow,
        status_level=status_level,
        overflow_first_index=overflow_first_index,
        overflow_tracks_count=overflow_tracks_count,
        total_duration_sec=total_duration,
        total_size_bytes=total_size,
        track_count=len(tracks),
    )


class AudioPreviewPlayer:
    """Player inline leve com pygame.mixer.music, progresso/seek e fallback ffmpeg para M4A/WMA."""

    def __init__(self) -> None:
        self._pygame = None
        self._initialized = False
        self.current_path: Optional[str] = None
        self._loaded_target_path: Optional[str] = None
        self.state: str = "stopped"  # "stopped" | "playing" | "paused"
        self.duration_sec: float = 0.0
        self._start_offset_sec: float = 0.0
        self._paused_pos_sec: float = 0.0
        self._temp_wav: Optional[str] = None

    def _ensure_mixer(self) -> tuple[bool, str]:
        if self._initialized and self._pygame is not None:
            return True, ""
        try:
            import pygame

            self._pygame = pygame
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            self._initialized = True
            return True, ""
        except Exception as exc:
            return False, f"Não foi possível iniciar o áudio: {exc}"

    def _cleanup_temp_wav(self) -> None:
        if self._temp_wav and os.path.exists(self._temp_wav):
            try:
                os.remove(self._temp_wav)
            except OSError:
                pass
        self._temp_wav = None

    def _transcode_to_temp_wav(self, source_path: str) -> tuple[Optional[str], str]:
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            return (
                None,
                "Formato não suportado nativamente pelo player (instale o ffmpeg para prévia de M4A/WMA).",
            )

        fd, temp_path = tempfile.mkstemp(prefix="musicsorter_preview_", suffix=".wav")
        os.close(fd)
        cmd = [
            ffmpeg,
            "-y",
            "-loglevel",
            "error",
            "-i",
            source_path,
            "-vn",
            "-ar",
            "44100",
            "-ac",
            "2",
            temp_path,
        ]
        try:
            proc = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=_CREATE_NO_WINDOW,
                timeout=30,
                check=False,
            )
            if proc.returncode != 0 or not os.path.isfile(temp_path) or os.path.getsize(temp_path) == 0:
                if os.path.exists(temp_path):
                    os.remove(temp_path)
                return None, "Falha ao converter arquivo com ffmpeg para prévia."
            return temp_path, ""
        except Exception as exc:
            if os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except OSError:
                    pass
            return None, f"Erro ao preparar prévia com ffmpeg: {exc}"

    def play_or_toggle(self, path: str, duration_sec: float = 0.0) -> tuple[str, str]:
        """Inicia prévia da faixa ou alterna Play/Pause se já estiver selecionada."""
        norm_path = os.path.normpath(os.path.abspath(path))
        ok, err = self._ensure_mixer()
        if not ok or self._pygame is None:
            return "error", err

        if not os.path.isfile(norm_path):
            return "error", f"Arquivo não encontrado: {os.path.basename(norm_path)}"

        music = self._pygame.mixer.music

        if self.current_path == norm_path:
            if self.state == "playing":
                try:
                    self._paused_pos_sec = self.get_position_sec()
                    music.pause()
                    self.state = "paused"
                    return "paused", f"Pausado: {os.path.basename(norm_path)}"
                except Exception as exc:
                    return "error", f"Erro ao pausar: {exc}"
            if self.state == "paused":
                try:
                    music.unpause()
                    self.state = "playing"
                    return "playing", f"Reproduzindo: {os.path.basename(norm_path)}"
                except Exception as exc:
                    return "error", f"Erro ao retomar: {exc}"

        self.stop()
        if duration_sec <= 0.0:
            trk = read_track(norm_path)
            if trk is not None:
                duration_sec = trk.duration_sec

        ext = os.path.splitext(norm_path)[1].lower()
        target_path = norm_path
        used_fallback = False

        if ext in (".m4a", ".wma"):
            temp_wav, conv_err = self._transcode_to_temp_wav(norm_path)
            if not temp_wav:
                return "error", conv_err
            self._temp_wav = temp_wav
            target_path = temp_wav
            used_fallback = True

        try:
            music.load(target_path)
            music.play()
        except Exception:
            if used_fallback:
                self.stop()
                return "error", f"Não foi possível reproduzir {os.path.basename(norm_path)}."
            # Tenta fallback ffmpeg mesmo para formatos teóricos como mp3/flac problemáticos
            temp_wav, conv_err = self._transcode_to_temp_wav(norm_path)
            if not temp_wav:
                self.stop()
                return "error", conv_err
            self._temp_wav = temp_wav
            target_path = temp_wav
            try:
                music.load(temp_wav)
                music.play()
            except Exception as exc:
                self.stop()
                return "error", f"Erro ao reproduzir faixa: {exc}"

        self.current_path = norm_path
        self._loaded_target_path = target_path
        self.duration_sec = max(0.0, float(duration_sec))
        self._start_offset_sec = 0.0
        self._paused_pos_sec = 0.0
        self.state = "playing"
        return "playing", f"Reproduzindo: {os.path.basename(norm_path)}"

    def get_position_sec(self) -> float:
        """Retorna a posição atual da prévia em segundos."""
        if not self._initialized or self._pygame is None or self.state == "stopped":
            return 0.0
        if self.state == "paused":
            return self._paused_pos_sec
        try:
            pos_ms = self._pygame.mixer.music.get_pos()
            if pos_ms < 0:
                pos = self._start_offset_sec
            else:
                pos = self._start_offset_sec + (pos_ms / 1000.0)
            if self.duration_sec > 0.0:
                return min(self.duration_sec, max(0.0, pos))
            return max(0.0, pos)
        except Exception:
            return self._start_offset_sec

    def seek(self, position_sec: float) -> tuple[str, str]:
        """Reposiciona a faixa atual em position_sec segundos."""
        if (
            not self._initialized
            or self._pygame is None
            or not self.current_path
            or not self._loaded_target_path
            or self.state == "stopped"
        ):
            return "stopped", "Nenhuma prévia ativa."

        target = max(0.0, float(position_sec))
        if self.duration_sec > 0.0:
            target = min(max(0.0, self.duration_sec - 0.05), target)

        was_paused = self.state == "paused"
        music = self._pygame.mixer.music
        try:
            music.play(start=target)
            self._start_offset_sec = target
            self._paused_pos_sec = target
            if was_paused:
                music.pause()
                self.state = "paused"
            else:
                self.state = "playing"
            return self.state, f"Posição: {format_duration(target)}"
        except Exception as exc:
            return "error", f"Seek não suportado neste formato: {exc}"

    def is_playing(self) -> bool:
        if not self._initialized or self._pygame is None or self.state != "playing":
            return False
        try:
            return bool(self._pygame.mixer.music.get_busy())
        except Exception:
            return False

    def stop(self) -> None:
        if self._initialized and self._pygame is not None:
            try:
                self._pygame.mixer.music.stop()
            except Exception:
                pass
            try:
                self._pygame.mixer.music.unload()
            except Exception:
                pass
        self.current_path = None
        self._loaded_target_path = None
        self.duration_sec = 0.0
        self._start_offset_sec = 0.0
        self._paused_pos_sec = 0.0
        self.state = "stopped"
        self._cleanup_temp_wav()

    def cleanup(self) -> None:
        self.stop()
        if self._initialized and self._pygame is not None:
            try:
                self._pygame.mixer.quit()
            except Exception:
                pass
        self._initialized = False


def export_ready_folder(
    tracks: list[Track],
    dest_dir: str,
    progress_cb: Optional[Callable[[int, int, str], None]] = None,
) -> ExportResult:
    """Copia arquivos para dest_dir com prefixo numérico pronto para o CDBurnerXP."""
    os.makedirs(dest_dir, exist_ok=True)
    total = len(tracks)
    width = max(2, len(str(total)))
    copied_count = 0
    missing_paths: list[str] = []
    used_names: set[str] = set()

    for idx, track in enumerate(tracks, start=1):
        if not os.path.isfile(track.path):
            missing_paths.append(track.path)
            if progress_cb:
                progress_cb(idx, total, f"[ausente] {track.filename}")
            continue

        safe_name = sanitize_filename(track.filename)
        dest_name = f"{idx:0{width}d} - {safe_name}"
        stem, ext = os.path.splitext(dest_name)
        suffix = 2
        while dest_name.lower() in used_names:
            dest_name = f"{stem} ({suffix}){ext}"
            suffix += 1
        used_names.add(dest_name.lower())

        dest_path = os.path.join(dest_dir, dest_name)
        shutil.copy2(track.path, dest_path)
        copied_count += 1
        if progress_cb:
            progress_cb(idx, total, dest_name)

    return ExportResult(
        copied_count=copied_count,
        missing_paths=missing_paths,
        dest_dir=dest_dir,
    )


def export_m3u(tracks: list[Track], output_path: str) -> int:
    """Gera playlist .m3u (UTF-8 BOM) com caminhos absolutos na ordem exata."""
    parent = os.path.dirname(os.path.abspath(output_path))
    if parent:
        os.makedirs(parent, exist_ok=True)

    lines = ["#EXTM3U"]
    for track in tracks:
        seconds = int(round(max(0.0, track.duration_sec)))
        lines.append(f"#EXTINF:{seconds},{track.stem}")
        lines.append(track.path)

    with open(output_path, "w", encoding="utf-8-sig", newline="\r\n") as fh:
        fh.write("\n".join(lines) + "\n")
    return len(tracks)


def export_tracklist_txt(tracks: list[Track], output_path: str, mode: str) -> int:
    """Gera tracklist numerada com durações pronta para capa/encarte de CD."""
    parent = os.path.dirname(os.path.abspath(output_path))
    if parent:
        os.makedirs(parent, exist_ok=True)

    stats = calculate_capacity(tracks, mode)
    width = max(2, len(str(len(tracks))))
    mode_label = "CD de Dados / MP3 (700 MB)" if stats.mode == "data" else "CD de Áudio (80 min)"
    date_str = datetime.now().strftime("%d/%m/%Y %H:%M")

    lines = [
        "TRACKLIST - MUSICSORTER",
        f"Modo: {mode_label}",
        f"Data: {date_str}",
        (
            f"Faixas: {stats.track_count} | "
            f"Duração total: {format_duration(stats.total_duration_sec)} | "
            f"Tamanho total: {format_size_mb(stats.total_size_bytes)}"
        ),
        "-" * 60,
    ]
    for idx, track in enumerate(tracks, start=1):
        lines.append(f"{idx:0{width}d}. {track.stem} — {track.duration_str}")

    with open(output_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")
    return len(tracks)


def save_project(tracks: list[Track], mode: str, output_path: str) -> None:
    """Salva o projeto (modo + ordem das faixas) em JSON."""
    parent = os.path.dirname(os.path.abspath(output_path))
    if parent:
        os.makedirs(parent, exist_ok=True)

    payload = {
        "version": 1,
        "mode": "data" if mode == "data" else "audio",
        "tracks": [
            {
                "path": t.path,
                "filename": t.filename,
                "duration_sec": round(t.duration_sec, 3),
                "size_bytes": t.size_bytes,
            }
            for t in tracks
        ],
    }
    with open(output_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)


def load_project(input_path: str) -> tuple[str, list[Track], list[str]]:
    """Carrega projeto JSON validando a existência e metadados de cada faixa."""
    with open(input_path, "r", encoding="utf-8") as fh:
        data = json.load(fh)

    mode = data.get("mode", "audio")
    if mode not in ("audio", "data"):
        mode = "audio"

    tracks: list[Track] = []
    missing: list[str] = []
    for entry in data.get("tracks", []):
        path = entry.get("path", "") if isinstance(entry, dict) else str(entry)
        track = read_track(path)
        if track is None:
            missing.append(path)
        else:
            tracks.append(track)

    return mode, tracks, missing


def default_config() -> dict[str, object]:
    """Configurações padrão da aplicação."""
    return {
        "download_dir": os.path.join(os.path.expanduser("~"), "Music", "MusicSorter_Downloads"),
        "download_format": "mp3",
        "download_bitrate": "320k",
        "download_engine": "auto",
        "auto_add_downloaded": True,
    }


def load_config() -> dict[str, object]:
    """Carrega preferências do usuário em ~/.musicsorter_config.json."""
    cfg = default_config()
    if not os.path.isfile(CONFIG_PATH):
        return cfg
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
        if isinstance(raw, dict):
            cfg.update(raw)
    except Exception:
        pass
    return cfg


def save_config(cfg: dict[str, object]) -> None:
    """Persiste preferências do usuário em ~/.musicsorter_config.json."""
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, ensure_ascii=False, indent=2)
    except OSError:
        pass
