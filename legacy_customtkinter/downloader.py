"""Integração assíncrona com spotdl (Spotify/YouTube/busca) e yt-dlp."""

from __future__ import annotations

from dataclasses import dataclass, field
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from typing import Callable, Optional

from audio_utils import SUPPORTED_EXTENSIONS

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_YOUTUBE_URL_RE = re.compile(r"(youtube\.com|youtu\.be|music\.youtube\.com)", re.IGNORECASE)
_FOUND_SONGS_RE = re.compile(r"Found\s+(\d+)\s+songs?", re.IGNORECASE)
_DONE_SONG_RE = re.compile(r"^(?:Downloaded|Skipping)\b", re.IGNORECASE)
_SKIPPING_NAME_RE = re.compile(r"Skipping\s+(.+?)(?:\s+\(file already exists\)|\s+\(duplicate\))?$", re.IGNORECASE)
_ERROR_LINE_RE = re.compile(r"(?:LookupError|AudioProviderError|FFmpegError|\bError:|Traceback)", re.IGNORECASE)
_YTDLP_MARKER = "MUSICSORTER_FILE:"

_cmd_cache: dict[str, Optional[list[str]]] = {}


@dataclass
class DownloadRequest:
    """Parâmetros de uma solicitação de download."""

    query: str
    output_dir: str
    audio_format: str = "mp3"
    bitrate: str = "320k"
    engine: str = "auto"  # "auto" | "yt-dlp"


@dataclass
class DownloadResult:
    """Resultado consolidado de um download."""

    success: bool
    cancelled: bool
    files: list[str] = field(default_factory=list)
    message: str = ""
    return_code: int = 0


def _norm_path(path: str) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(path)))


def is_youtube_url(query: str) -> bool:
    """Retorna True se o texto parecer uma URL do YouTube / YouTube Music."""
    return bool(_YOUTUBE_URL_RE.search(query))


def _iter_system_pythons() -> list[str]:
    """Localiza executáveis Python fora do .venv atual para usar ferramentas globais."""
    candidates: list[str] = []
    seen: set[str] = set()
    current_prefix = _norm_path(sys.prefix)
    current_exe = _norm_path(sys.executable) if not getattr(sys, "frozen", False) else ""

    def add_candidate(raw: str) -> None:
        if not raw:
            return
        expanded = os.path.expandvars(raw)
        if not os.path.isfile(expanded):
            return
        norm = _norm_path(expanded)
        if norm in seen or norm == current_exe:
            return
        # Ignora executáveis dentro do mesmo .venv
        if not getattr(sys, "frozen", False) and norm.startswith(current_prefix):
            return
        seen.add(norm)
        candidates.append(expanded)

    # 1. Todos os python.exe encontrados no PATH
    for directory in os.environ.get("PATH", "").split(os.pathsep):
        if not directory:
            continue
        for name in ("python.exe", "python3.exe", "python"):
            add_candidate(os.path.join(directory, name))

    # 2. Alias padrão do Python instalado via Microsoft Store
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if local_app_data:
        add_candidate(os.path.join(local_app_data, "Microsoft", "WindowsApps", "python.exe"))
        add_candidate(os.path.join(local_app_data, "Microsoft", "WindowsApps", "python3.exe"))

    # 3. Launcher oficial do Windows (py.exe)
    py_launcher = shutil.which("py")
    if py_launcher:
        add_candidate(py_launcher)

    # 4. Python base do pyvenv.cfg (quando rodando de um .venv)
    if getattr(sys, "base_prefix", sys.prefix) != sys.prefix:
        add_candidate(os.path.join(sys.base_prefix, "python.exe"))

    return candidates


def _find_python_cli(exe_name: str, module_name: str) -> Optional[list[str]]:
    """Encontra um CLI Python como executável no PATH, no Python atual ou no sistema."""
    if module_name in _cmd_cache:
        return _cmd_cache[module_name]

    direct = shutil.which(exe_name)
    if direct:
        _cmd_cache[module_name] = [direct]
        return _cmd_cache[module_name]

    if not getattr(sys, "frozen", False):
        try:
            if importlib.util.find_spec(module_name) is not None:
                _cmd_cache[module_name] = [sys.executable, "-m", module_name]
                return _cmd_cache[module_name]
        except Exception:
            pass

    for py_exe in _iter_system_pythons():
        try:
            proc = subprocess.run(
                [py_exe, "-c", f"import {module_name}"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=_CREATE_NO_WINDOW,
                timeout=8,
                check=False,
            )
            if proc.returncode == 0:
                _cmd_cache[module_name] = [py_exe, "-m", module_name]
                return _cmd_cache[module_name]
        except Exception:
            continue

    _cmd_cache[module_name] = None
    return None


def find_spotdl_cmd() -> Optional[list[str]]:
    """Retorna o comando base para executar spotdl (ex.: [python, '-m', 'spotdl'])."""
    return _find_python_cli("spotdl", "spotdl")


def find_ytdlp_cmd() -> Optional[list[str]]:
    """Retorna o comando base para executar yt-dlp (ex.: [python, '-m', 'yt_dlp'])."""
    return _find_python_cli("yt-dlp", "yt_dlp")


def get_available_engines() -> dict[str, bool]:
    """Informa quais motores de download estão disponíveis na máquina."""
    return {
        "spotdl": find_spotdl_cmd() is not None,
        "yt-dlp": find_ytdlp_cmd() is not None,
    }


def clear_engine_cache() -> None:
    """Limpa o cache de descoberta de comandos (útil após instalar dependências)."""
    _cmd_cache.clear()


def parse_m3u_paths(m3u_path: str, base_dir: str) -> list[str]:
    """Extrai caminhos existentes de um arquivo .m3u mantendo a ordem exata."""
    if not m3u_path or not os.path.isfile(m3u_path):
        return []

    found: list[str] = []
    seen: set[str] = set()
    content = ""
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            with open(m3u_path, "r", encoding=encoding) as fh:
                content = fh.read()
            break
        except UnicodeDecodeError:
            continue

    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        candidate = line if os.path.isabs(line) else os.path.join(base_dir, line)
        abs_path = os.path.normpath(os.path.abspath(candidate))
        norm = _norm_path(abs_path)
        if os.path.isfile(abs_path) and norm not in seen:
            seen.add(norm)
            found.append(abs_path)

    return found


def parse_spotdl_progress(line: str) -> tuple[Optional[str], Optional[int]]:
    """Interpreta uma linha de log do spotdl em evento de progresso ('found'|'done'|'error')."""
    text = line.strip()
    if not text:
        return None, None

    match_found = _FOUND_SONGS_RE.search(text)
    if match_found:
        return "found", int(match_found.group(1))

    if _DONE_SONG_RE.search(text):
        return "done", None

    if _ERROR_LINE_RE.search(text):
        return "error", None

    return None, None


def snapshot_audio_files(folder: str) -> dict[str, float]:
    """Registra mapa {caminho_absoluto: mtime} dos arquivos de áudio em uma pasta."""
    result: dict[str, float] = {}
    if not os.path.isdir(folder):
        return result
    try:
        for fname in os.listdir(folder):
            ext = os.path.splitext(fname)[1].lower()
            if ext not in SUPPORTED_EXTENSIONS:
                continue
            fpath = os.path.normpath(os.path.abspath(os.path.join(folder, fname)))
            try:
                result[fpath] = os.path.getmtime(fpath)
            except OSError:
                continue
    except OSError:
        pass
    return result


def _match_skipped_files(skipped_names: list[str], folder: str) -> list[str]:
    if not skipped_names or not os.path.isdir(folder):
        return []

    by_stem: dict[str, str] = {}
    for fname in os.listdir(folder):
        stem, ext = os.path.splitext(fname)
        if ext.lower() in SUPPORTED_EXTENSIONS:
            by_stem[stem.lower().strip()] = os.path.normpath(os.path.abspath(os.path.join(folder, fname)))

    matched: list[str] = []
    seen: set[str] = set()
    for name in skipped_names:
        key = name.lower().strip()
        candidate = by_stem.get(key)
        if candidate is None:
            for stem_key, full_path in by_stem.items():
                if key and (key in stem_key or stem_key in key):
                    candidate = full_path
                    break
        if candidate and _norm_path(candidate) not in seen:
            seen.add(_norm_path(candidate))
            matched.append(candidate)
    return matched


class MusicDownloader:
    """Executa spotdl ou yt-dlp em segundo plano com streaming de log e cancelamento."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._process: Optional[subprocess.Popen[str]] = None
        self._cancel_requested = False

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._process is not None and self._process.poll() is None

    def cancel(self) -> None:
        """Solicita encerramento imediato do processo de download ativo."""
        with self._lock:
            self._cancel_requested = True
            proc = self._process

        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
            except OSError:
                pass
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                try:
                    proc.kill()
                except OSError:
                    pass

    def _build_env(self) -> dict[str, str]:
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUTF8"] = "1"
        return env

    def _run_spotdl(
        self,
        cmd_base: list[str],
        request: DownloadRequest,
        on_log: Optional[Callable[[str], None]],
        on_progress: Optional[Callable[[int, int, str], None]],
    ) -> DownloadResult:
        fd, temp_m3u = tempfile.mkstemp(prefix="musicsorter_spotdl_", suffix=".m3u")
        os.close(fd)
        # Remove o arquivo vazio para o spotdl criar o M3U limpo
        try:
            os.remove(temp_m3u)
        except OSError:
            pass

        cmd = [
            *cmd_base,
            "download",
            request.query,
            "--output",
            "{artists} - {title}.{output-ext}",
            "--format",
            request.audio_format,
            "--overwrite",
            "skip",
            "--simple-tui",
            "--print-errors",
            "--m3u",
            temp_m3u,
        ]
        if request.bitrate != "auto" and request.audio_format not in ("wav", "flac"):
            cmd.extend(["--bitrate", request.bitrate])

        before_snap = snapshot_audio_files(request.output_dir)
        completed = 0
        total = 0
        skipped_names: list[str] = []
        return_code = -1

        try:
            if on_log:
                on_log(f"[spotdl] Iniciando: {request.query}")
            if on_progress:
                on_progress(0, 0, "Conectando ao spotdl...")

            proc = subprocess.Popen(
                cmd,
                cwd=request.output_dir,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                env=self._build_env(),
                creationflags=_CREATE_NO_WINDOW,
            )
            with self._lock:
                self._process = proc

            if proc.stdout is not None:
                for raw_line in proc.stdout:
                    line = raw_line.rstrip("\r\n")
                    if not line:
                        continue
                    if on_log:
                        on_log(line)

                    event, count = parse_spotdl_progress(line)
                    if event == "found" and count is not None:
                        total = count
                        if on_progress:
                            on_progress(completed, total, f"Encontradas {total} faixa(s)...")
                    elif event == "done":
                        completed += 1
                        skip_match = _SKIPPING_NAME_RE.search(line.strip())
                        if skip_match:
                            skipped_names.append(skip_match.group(1).strip())
                        summary = line.strip()
                        if len(summary) > 68:
                            summary = summary[:65] + "..."
                        if on_progress:
                            on_progress(completed, total, summary)
                    elif event == "error":
                        if on_progress:
                            on_progress(completed, total, "Aviso durante o download (veja o log)")

            proc.wait()
            return_code = proc.returncode or 0

            with self._lock:
                was_cancelled = self._cancel_requested

            if was_cancelled:
                return DownloadResult(
                    success=False,
                    cancelled=True,
                    files=[],
                    message="Download cancelado pelo usuário.",
                    return_code=return_code,
                )

            files = parse_m3u_paths(temp_m3u, request.output_dir)
            seen = {_norm_path(p) for p in files}

            after_snap = snapshot_audio_files(request.output_dir)
            changed_files = [
                path
                for path, mtime in after_snap.items()
                if path not in before_snap or mtime > before_snap[path] + 0.5
            ]
            changed_files.sort(key=lambda p: after_snap.get(p, 0.0))
            for fpath in changed_files:
                norm = _norm_path(fpath)
                if norm not in seen:
                    seen.add(norm)
                    files.append(fpath)

            if not files and skipped_names:
                files = _match_skipped_files(skipped_names, request.output_dir)

            if files:
                msg = f"{len(files)} faixa(s) pronta(s) via spotdl."
                return DownloadResult(
                    success=True,
                    cancelled=False,
                    files=files,
                    message=msg,
                    return_code=return_code,
                )

            if return_code == 0:
                return DownloadResult(
                    success=False,
                    cancelled=False,
                    files=[],
                    message="Nenhuma faixa foi baixada ou encontrada para esse link.",
                    return_code=return_code,
                )

            return DownloadResult(
                success=False,
                cancelled=False,
                files=[],
                message=f"spotdl encerrou com erro (código {return_code}).",
                return_code=return_code,
            )
        except Exception as exc:
            return DownloadResult(
                success=False,
                cancelled=False,
                files=[],
                message=f"Falha ao executar spotdl: {exc}",
                return_code=-1,
            )
        finally:
            with self._lock:
                self._process = None
            if os.path.exists(temp_m3u):
                try:
                    os.remove(temp_m3u)
                except OSError:
                    pass

    def _run_ytdlp(
        self,
        cmd_base: list[str],
        request: DownloadRequest,
        on_log: Optional[Callable[[str], None]],
        on_progress: Optional[Callable[[int, int, str], None]],
    ) -> DownloadResult:
        cmd = [
            *cmd_base,
            "-x",
            "--audio-format",
            request.audio_format,
            "--embed-metadata",
            "--newline",
            "--no-overwrites",
            "-o",
            os.path.join(request.output_dir, "%(title)s.%(ext)s"),
            "--print",
            f"after_move:{_YTDLP_MARKER}%(filepath)s",
        ]
        if request.bitrate != "auto" and request.audio_format in ("mp3", "m4a"):
            cmd.extend(["--audio-quality", request.bitrate.upper()])
        cmd.append(request.query)

        before_snap = snapshot_audio_files(request.output_dir)
        printed_files: list[str] = []
        completed = 0
        return_code = -1

        try:
            if on_log:
                on_log(f"[yt-dlp] Iniciando: {request.query}")
            if on_progress:
                on_progress(0, 0, "Baixando via yt-dlp...")

            proc = subprocess.Popen(
                cmd,
                cwd=request.output_dir,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                env=self._build_env(),
                creationflags=_CREATE_NO_WINDOW,
            )
            with self._lock:
                self._process = proc

            if proc.stdout is not None:
                for raw_line in proc.stdout:
                    line = raw_line.rstrip("\r\n")
                    if not line:
                        continue
                    if line.startswith(_YTDLP_MARKER):
                        fpath = line[len(_YTDLP_MARKER) :].strip()
                        if os.path.isfile(fpath):
                            printed_files.append(os.path.normpath(os.path.abspath(fpath)))
                            completed += 1
                            if on_progress:
                                on_progress(
                                    completed,
                                    0,
                                    f"Concluída: {os.path.basename(fpath)}",
                                )
                        continue
                    if on_log:
                        on_log(line)

            proc.wait()
            return_code = proc.returncode or 0

            with self._lock:
                was_cancelled = self._cancel_requested

            if was_cancelled:
                return DownloadResult(
                    success=False,
                    cancelled=True,
                    files=[],
                    message="Download cancelado pelo usuário.",
                    return_code=return_code,
                )

            files: list[str] = []
            seen: set[str] = set()
            for fpath in printed_files:
                norm = _norm_path(fpath)
                if norm not in seen and os.path.isfile(fpath):
                    seen.add(norm)
                    files.append(fpath)

            after_snap = snapshot_audio_files(request.output_dir)
            changed_files = [
                path
                for path, mtime in after_snap.items()
                if path not in before_snap or mtime > before_snap[path] + 0.5
            ]
            changed_files.sort(key=lambda p: after_snap.get(p, 0.0))
            for fpath in changed_files:
                norm = _norm_path(fpath)
                if norm not in seen:
                    seen.add(norm)
                    files.append(fpath)

            if files:
                return DownloadResult(
                    success=True,
                    cancelled=False,
                    files=files,
                    message=f"{len(files)} faixa(s) pronta(s) via yt-dlp.",
                    return_code=return_code,
                )

            return DownloadResult(
                success=False,
                cancelled=False,
                files=[],
                message=f"yt-dlp encerrou sem arquivos novos (código {return_code}).",
                return_code=return_code,
            )
        except Exception as exc:
            return DownloadResult(
                success=False,
                cancelled=False,
                files=[],
                message=f"Falha ao executar yt-dlp: {exc}",
                return_code=-1,
            )
        finally:
            with self._lock:
                self._process = None

    def download(
        self,
        request: DownloadRequest,
        on_log: Optional[Callable[[str], None]] = None,
        on_progress: Optional[Callable[[int, int, str], None]] = None,
    ) -> DownloadResult:
        """Executa o download escolhendo spotdl/yt-dlp conforme modo e disponibilidade."""
        query = request.query.strip()
        if not query:
            return DownloadResult(
                success=False,
                cancelled=False,
                message="Cole um link do Spotify/YouTube ou digite o nome da música.",
            )

        with self._lock:
            self._cancel_requested = False

        os.makedirs(request.output_dir, exist_ok=True)
        cleaned_req = DownloadRequest(
            query=query,
            output_dir=request.output_dir,
            audio_format=request.audio_format,
            bitrate=request.bitrate,
            engine=request.engine,
        )

        spotdl_cmd = find_spotdl_cmd()
        ytdlp_cmd = find_ytdlp_cmd()

        if cleaned_req.engine == "yt-dlp":
            if not ytdlp_cmd:
                return DownloadResult(
                    success=False,
                    cancelled=False,
                    message="yt-dlp não foi encontrado neste computador.",
                )
            return self._run_ytdlp(ytdlp_cmd, cleaned_req, on_log, on_progress)

        # Modo automático: tenta spotdl primeiro; fallback para yt-dlp em links YouTube ou se spotdl faltar
        if spotdl_cmd:
            result = self._run_spotdl(spotdl_cmd, cleaned_req, on_log, on_progress)
            if result.success or result.cancelled:
                return result
            if is_youtube_url(query) and ytdlp_cmd:
                if on_log:
                    on_log("[auto] spotdl não retornou faixas para URL do YouTube; tentando fallback com yt-dlp...")
                return self._run_ytdlp(ytdlp_cmd, cleaned_req, on_log, on_progress)
            return result

        if ytdlp_cmd:
            if on_log:
                on_log("[auto] spotdl não encontrado; usando yt-dlp.")
            return self._run_ytdlp(ytdlp_cmd, cleaned_req, on_log, on_progress)

        return DownloadResult(
            success=False,
            cancelled=False,
            message="Nem spotdl nem yt-dlp foram encontrados no sistema.",
        )
