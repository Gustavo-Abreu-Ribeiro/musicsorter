"""Testes unitários para audio_utils e parsers/descoberta de downloader."""

from __future__ import annotations

import os
from pathlib import Path
import struct
import wave

import pytest

from audio_utils import (
    AUDIO_CD_LIMIT_SEC,
    DATA_CD_LIMIT_BYTES,
    Track,
    calculate_capacity,
    export_m3u,
    export_ready_folder,
    export_tracklist_txt,
    format_duration,
    format_size_mb,
    load_project,
    read_track,
    sanitize_filename,
    save_project,
    scan_paths,
)
from downloader import (
    find_spotdl_cmd,
    find_ytdlp_cmd,
    is_youtube_url,
    parse_m3u_paths,
    parse_spotdl_progress,
)


def _create_wav(path: Path, duration_sec: float = 1.0, sample_rate: int = 8000) -> Path:
    n_frames = int(round(duration_sec * sample_rate))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack("<h", 0) * n_frames)
    return path


def test_formatting_and_sanitization() -> None:
    assert format_duration(0) == "00:00"
    assert format_duration(65.4) == "01:05"
    assert format_duration(4800) == "80:00"
    assert format_duration(6125) == "102:05"
    assert format_size_mb(DATA_CD_LIMIT_BYTES) == "700.0 MB"
    assert sanitize_filename('faixa: "a/b"?*') == "faixa_ _a_b___"


def test_read_track_and_scan_paths(tmp_path: Path) -> None:
    wav1 = _create_wav(tmp_path / "faixa 2.wav", duration_sec=2.0)
    wav2 = _create_wav(tmp_path / "faixa 10.wav", duration_sec=1.5)
    ignored = tmp_path / "notas.txt"
    ignored.write_text("ignorar", encoding="utf-8")
    corrupt = tmp_path / "quebrado.mp3"
    corrupt.write_bytes(b"nao e um mp3 valido")

    t1 = read_track(str(wav1))
    assert t1 is not None
    assert t1.ext == ".wav"
    assert pytest.approx(t1.duration_sec, abs=0.05) == 2.0
    assert t1.size_bytes == os.path.getsize(wav1)
    assert read_track(str(ignored)) is None
    assert read_track(str(corrupt)) is None

    tracks, skipped = scan_paths([str(tmp_path), str(corrupt)])
    assert [t.filename for t in tracks] == ["faixa 2.wav", "faixa 10.wav"]
    assert str(corrupt) in skipped


def test_calculate_capacity_audio_thresholds() -> None:
    def mk(sec: float, size: int = 1000) -> Track:
        return Track(path=f"/{sec}.mp3", filename=f"{sec}.mp3", duration_sec=sec, size_bytes=size, ext=".mp3")

    # < 85% -> ok
    stats_ok = calculate_capacity([mk(1000), mk(2000)], "audio")
    assert stats_ok.status_level == "ok"
    assert stats_ok.overflow_first_index is None
    assert stats_ok.overflow_tracks_count == 0
    assert stats_ok.remaining == AUDIO_CD_LIMIT_SEC - 3000

    # 85%..100% (incluindo limite exato) -> warn
    stats_warn = calculate_capacity([mk(AUDIO_CD_LIMIT_SEC)], "audio")
    assert stats_warn.status_level == "warn"
    assert stats_warn.percent == pytest.approx(100.0)
    assert stats_warn.remaining == 0.0
    assert stats_warn.overflow_first_index is None

    # > 100% -> over
    stats_over = calculate_capacity([mk(4000), mk(900), mk(300)], "audio")
    assert stats_over.status_level == "over"
    assert stats_over.overflow == pytest.approx(400.0)
    assert stats_over.overflow_first_index == 1
    assert stats_over.overflow_tracks_count == 2


def test_calculate_capacity_data_thresholds() -> None:
    def mk(size: int) -> Track:
        return Track(path=f"/{size}.mp3", filename=f"{size}.mp3", duration_sec=180.0, size_bytes=size, ext=".mp3")

    stats_ok = calculate_capacity([mk(500 * 1024 * 1024)], "data")
    assert stats_ok.status_level == "ok"

    stats_exact = calculate_capacity([mk(DATA_CD_LIMIT_BYTES)], "data")
    assert stats_exact.status_level == "warn"
    assert stats_exact.overflow_tracks_count == 0

    stats_over = calculate_capacity([mk(600 * 1024 * 1024), mk(120 * 1024 * 1024), mk(5 * 1024 * 1024)], "data")
    assert stats_over.status_level == "over"
    assert stats_over.overflow == pytest.approx(25 * 1024 * 1024)
    assert stats_over.overflow_first_index == 1
    assert stats_over.overflow_tracks_count == 2


def test_export_ready_folder_and_padding(tmp_path: Path) -> None:
    src = _create_wav(tmp_path / "Minha Musica.wav", duration_sec=0.5)
    t = read_track(str(src))
    assert t is not None
    missing_track = Track(
        path=str(tmp_path / "sumiu.mp3"),
        filename="sumiu.mp3",
        duration_sec=120.0,
        size_bytes=1024,
        ext=".mp3",
    )

    dest = tmp_path / "cd_pronto"
    progress_calls: list[tuple[int, int, str]] = []
    res = export_ready_folder([t, missing_track, t], str(dest), progress_cb=lambda i, n, name: progress_calls.append((i, n, name)))

    assert res.copied_count == 2
    assert len(res.missing_paths) == 1
    assert len(progress_calls) == 3
    exported_names = sorted(p.name for p in dest.iterdir())
    assert exported_names == ["01 - Minha Musica.wav", "03 - Minha Musica.wav"]

    # >= 100 faixas deve usar 3 dígitos
    dest_100 = tmp_path / "cd_100"
    res_100 = export_ready_folder([t] * 100, str(dest_100))
    assert res_100.copied_count == 100
    names_100 = sorted(p.name for p in dest_100.iterdir())
    assert names_100[0] == "001 - Minha Musica.wav"
    assert names_100[-1] == "100 - Minha Musica.wav"


def test_export_m3u_txt_and_project_roundtrip(tmp_path: Path) -> None:
    w1 = _create_wav(tmp_path / "Abertura.wav", duration_sec=2.0)
    w2 = _create_wav(tmp_path / "Final.wav", duration_sec=3.0)
    t1 = read_track(str(w1))
    t2 = read_track(str(w2))
    assert t1 is not None and t2 is not None

    m3u_path = tmp_path / "cd.m3u"
    assert export_m3u([t1, t2], str(m3u_path)) == 2
    m3u_text = m3u_path.read_text(encoding="utf-8-sig")
    assert m3u_text.startswith("#EXTM3U")
    assert str(w1) in m3u_text and str(w2) in m3u_text

    txt_path = tmp_path / "capa.txt"
    assert export_tracklist_txt([t1, t2], str(txt_path), "audio") == 2
    txt_content = txt_path.read_text(encoding="utf-8")
    assert "01. Abertura — 00:02" in txt_content
    assert "02. Final — 00:03" in txt_content

    proj_path = tmp_path / "projeto.json"
    ghost = Track(path=str(tmp_path / "fantasma.mp3"), filename="fantasma.mp3", duration_sec=10, size_bytes=100, ext=".mp3")
    save_project([t2, ghost, t1], "data", str(proj_path))
    mode, loaded, missing = load_project(str(proj_path))
    assert mode == "data"
    assert [t.filename for t in loaded] == ["Final.wav", "Abertura.wav"]
    assert missing == [ghost.path]


def test_downloader_parsers_and_url_detection(tmp_path: Path) -> None:
    assert is_youtube_url("https://www.youtube.com/watch?v=abc123")
    assert is_youtube_url("https://youtu.be/abc123")
    assert is_youtube_url("https://music.youtube.com/playlist?list=PL123")
    assert not is_youtube_url("https://open.spotify.com/playlist/0FoBQqwEzAoBWlDzcswX1A")

    assert parse_spotdl_progress("Found 22 songs in My Playlist (Playlist)") == ("found", 22)
    assert parse_spotdl_progress("Downloaded \"Artista - Musica\": https://...") == ("done", None)
    assert parse_spotdl_progress("Skipping Artista - Musica (file already exists)") == ("done", None)
    assert parse_spotdl_progress("LookupError: No results found") == ("error", None)
    assert parse_spotdl_progress("Processing query...") == (None, None)

    w1 = _create_wav(tmp_path / "Um.wav", duration_sec=0.2)
    w2 = _create_wav(tmp_path / "Dois.wav", duration_sec=0.2)
    m3u = tmp_path / "spotdl_order.m3u"
    m3u.write_text(f"#EXTM3U\nDois.wav\n{w1}\nnao_existe.mp3\n", encoding="utf-8")
    ordered = parse_m3u_paths(str(m3u), str(tmp_path))
    assert ordered == [os.path.normpath(str(w2)), os.path.normpath(str(w1))]


def test_downloader_discovers_system_clis() -> None:
    spotdl_cmd = find_spotdl_cmd()
    ytdlp_cmd = find_ytdlp_cmd()
    assert spotdl_cmd is not None, "spotdl deveria ser encontrado no Python do sistema"
    assert ytdlp_cmd is not None, "yt-dlp deveria ser encontrado no Python do sistema"


def test_explorer_drop_extraction_and_async_backend(tmp_path: Path) -> None:
    import time
    from backend import MusicSorterBackend
    from main import extract_dropped_paths

    sub = tmp_path / "Pasta Com Acento Áudio"
    sub.mkdir()
    w1 = _create_wav(sub / "01_Faixa.wav", duration_sec=2.5)
    w2 = _create_wav(tmp_path / "02_Avulsa.wav", duration_sec=3.0)

    # Simula arquivo via pywebviewFullPath + pasta via _dnd_state['paths']
    dnd_leftover = [(sub.name, str(sub))]
    event = {
        "dataTransfer": {
            "files": [{"name": "02_Avulsa.wav", "pywebviewFullPath": str(w2)}]
        }
    }
    paths = extract_dropped_paths(event, dnd_leftover)
    assert len(paths) == 2
    assert len(dnd_leftover) == 0

    backend = MusicSorterBackend()
    try:
        res = backend.add_paths_async(paths)
        assert res["started"] is True

        for _ in range(60):
            if len(backend._items) == 2:
                break
            time.sleep(0.03)
        assert len(backend._items) == 2

        # Move, preview seek e remoção
        mv = backend.move_track(1, 0)
        assert mv["moved"] is True

        first_id = backend._items[0][0]
        p_on = backend.preview_toggle(first_id)
        if p_on["state"] == "playing":
            sk = backend.preview_seek(1.2)
            assert sk["preview"]["position_sec"] >= 1.0
            p_pause = backend.preview_toggle(first_id)
            assert p_pause["state"] == "paused"

        rm = backend.remove_track(first_id)
        assert rm["removed"] is True
        assert len(backend._items) == 1
    finally:
        backend.player.cleanup()

