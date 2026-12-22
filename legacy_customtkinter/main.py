"""MusicSorter — MS-80 CD-R Composer (camada visual OP-1 Field & TP-7 guiada por design_tokens.py)."""

from __future__ import annotations

import os
import threading
import tkinter as tk
from tkinter import filedialog
from typing import Callable, Optional

import customtkinter as ctk

from audio_utils import (
    AUDIO_CD_LIMIT_SEC,
    DATA_CD_LIMIT_BYTES,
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
    read_track,
    save_config,
    save_project,
    scan_paths,
)
from design_tokens import (
    DEFAULT_PALETTE,
    FONT_SIZE_LG,
    FONT_SIZE_MD,
    FONT_SIZE_SM,
    FONT_UI,
    FONT_WEIGHT_BOLD,
    FONT_WEIGHT_NORMAL,
    HEIGHT_DECK,
    HEIGHT_HEADER,
    HEIGHT_KEY,
    HEIGHT_KEY_SM,
    HEIGHT_PLAY_KEY,
    HEIGHT_ROW,
    HEIGHT_STATUS,
    PALETTES,
    RADIUS_MD,
    RADIUS_SM,
    SPACE_1,
    SPACE_2,
    SPACE_3,
    TRACK_COLS,
    WIDTH_ENCODER,
    WIDTH_SPEAKER,
    spaced,
)
from downloader import (
    DownloadRequest,
    DownloadResult,
    MusicDownloader,
    get_available_engines,
)
from te_widgets import (
    CompactOLEDDeck,
    EncoderTile,
    LEDDotRow,
    SculptedSpeakerTile,
    TactileCycleKey,
    TactileKey,
    TonalProgressTrack,
)

MODE_AUDIO_LABEL = "AUDIO 80M"
MODE_DATA_LABEL = "DATA 700M"
URL_PLACEHOLDER = "COLE LINK DO SPOTIFY / YOUTUBE OU DIGITE 'ARTISTA - MUSICA'..."


def _tok(palette_key: str, name: str) -> str:
    return str(PALETTES[palette_key][name])


def _normalize_palette_name(raw: object) -> str:
    val = str(raw or DEFAULT_PALETTE).lower()
    if val in ("xy", "blk", "black", "dark"):
        return "xy"
    return "field"


def _apply_track_grid(container: tk.Misc) -> None:
    """Aplica a grid fixa compartilhada entre o cabeçalho e todas as linhas do Track Sequencer."""
    container.grid_columnconfigure(0, minsize=TRACK_COLS.marker, weight=0)
    container.grid_columnconfigure(1, minsize=TRACK_COLS.handle, weight=0)
    container.grid_columnconfigure(2, minsize=TRACK_COLS.index, weight=0)
    container.grid_columnconfigure(3, minsize=TRACK_COLS.play, weight=0)
    container.grid_columnconfigure(4, minsize=180, weight=1)
    container.grid_columnconfigure(5, minsize=TRACK_COLS.time, weight=0)
    container.grid_columnconfigure(6, minsize=TRACK_COLS.size, weight=0)
    container.grid_columnconfigure(7, minsize=TRACK_COLS.seq, weight=0)
    container.grid_columnconfigure(8, minsize=TRACK_COLS.delete, weight=0)


class TrackRow(tk.Frame):
    """Linha de arquivo estilo TP-7: porcelana plana, hairline inferior, colunas fixas."""

    def __init__(
        self,
        master: tk.Misc,
        track: Track,
        palette_key: str,
        on_select: Callable[[TrackRow], None],
        on_play: Callable[[TrackRow], None],
        on_move_up: Callable[[TrackRow], None],
        on_move_down: Callable[[TrackRow], None],
        on_remove: Callable[[TrackRow], None],
        on_hover: Callable[[Optional[str]], None],
        on_drag_start: Callable[[TrackRow, object], None],
        on_drag_motion: Callable[[TrackRow, object], None],
        on_drag_end: Callable[[TrackRow, object], None],
    ) -> None:
        super().__init__(
            master,
            bg=_tok(palette_key, "panel"),
            bd=0,
            highlightthickness=0,
        )
        self.track = track
        self._palette_key = palette_key
        self._index = 0
        self._is_selected = False
        self._is_overflow = False
        self._is_playing = False
        self._is_paused = False
        self._is_hovered = False
        self._is_dragging = False
        self._is_drop_target = False
        self._on_select = on_select
        self._on_hover = on_hover

        # Conteúdo da linha + hairline inferior de 1px
        self.body = tk.Frame(self, bg=_tok(palette_key, "panel"), height=HEIGHT_ROW, bd=0, highlightthickness=0)
        self.body.pack(fill="x")
        self.body.grid_propagate(False)
        self.body.grid_rowconfigure(0, weight=1)
        _apply_track_grid(self.body)

        self.hairline = tk.Frame(self, bg=_tok(palette_key, "hairline"), height=1, bd=0, highlightthickness=0)
        self.hairline.pack(fill="x")

        # Col 0: Marcador vertical (laranja TE em selecionado / overflow)
        self.marker = tk.Frame(self.body, width=TRACK_COLS.marker, bg=_tok(palette_key, "panel"), bd=0)
        self.marker.grid(row=0, column=0, sticky="ns")

        # Col 1: Handle discreto de arrastar (pontinhos)
        self.drag_handle = tk.Label(
            self.body,
            text="⠿",
            bg=_tok(palette_key, "panel"),
            fg=_tok(palette_key, "text_muted"),
            font=(FONT_UI, FONT_SIZE_MD, FONT_WEIGHT_NORMAL),
            cursor="fleur",
            anchor="center",
        )
        self.drag_handle.grid(row=0, column=1, sticky="nsew")
        self.drag_handle.bind("<ButtonPress-1>", lambda e: on_drag_start(self, e))
        self.drag_handle.bind("<B1-Motion>", lambda e: on_drag_motion(self, e))
        self.drag_handle.bind("<ButtonRelease-1>", lambda e: on_drag_end(self, e))

        # Col 2: Número
        self.index_label = tk.Label(
            self.body,
            text="01",
            bg=_tok(palette_key, "panel"),
            fg=_tok(palette_key, "text_muted"),
            font=(FONT_UI, FONT_SIZE_MD, FONT_WEIGHT_NORMAL),
            anchor="center",
        )
        self.index_label.grid(row=0, column=2, sticky="nsew")

        # Col 3: Play/Pause minimalista
        self.play_cell = tk.Frame(self.body, bg=_tok(palette_key, "panel"), bd=0)
        self.play_cell.grid(row=0, column=3, sticky="nsew")
        self.play_btn = ctk.CTkButton(
            self.play_cell,
            text="▶",
            width=HEIGHT_PLAY_KEY,
            height=HEIGHT_PLAY_KEY,
            corner_radius=RADIUS_SM,
            border_width=1,
            border_color=_tok(palette_key, "border"),
            fg_color=_tok(palette_key, "bg"),
            hover_color=_tok(palette_key, "panel_hover"),
            text_color=_tok(palette_key, "text"),
            font=(FONT_UI, FONT_SIZE_SM, FONT_WEIGHT_NORMAL),
            command=lambda: on_play(self),
        )
        self.play_btn.place(relx=0.5, rely=0.5, anchor="center")

        # Col 4: Nome do arquivo
        self.name_label = tk.Label(
            self.body,
            text=track.filename,
            bg=_tok(palette_key, "panel"),
            fg=_tok(palette_key, "text"),
            font=(FONT_UI, FONT_SIZE_MD, FONT_WEIGHT_NORMAL),
            anchor="w",
            padx=SPACE_1,
        )
        self.name_label.grid(row=0, column=4, sticky="nsew")

        # Col 5: Duração
        self.duration_label = tk.Label(
            self.body,
            text=track.duration_str,
            bg=_tok(palette_key, "panel"),
            fg=_tok(palette_key, "text"),
            font=(FONT_UI, FONT_SIZE_MD, FONT_WEIGHT_NORMAL),
            anchor="e",
            padx=SPACE_1,
        )
        self.duration_label.grid(row=0, column=5, sticky="nsew")

        # Col 6: Tamanho
        self.size_label = tk.Label(
            self.body,
            text=track.size_str,
            bg=_tok(palette_key, "panel"),
            fg=_tok(palette_key, "text_muted"),
            font=(FONT_UI, FONT_SIZE_MD, FONT_WEIGHT_NORMAL),
            anchor="e",
            padx=SPACE_1,
        )
        self.size_label.grid(row=0, column=6, sticky="nsew")

        # Col 7: Ordenação ▲ ▼
        self.seq_cell = tk.Frame(self.body, bg=_tok(palette_key, "panel"), bd=0)
        self.seq_cell.grid(row=0, column=7, sticky="nsew")
        seq_inner = tk.Frame(self.seq_cell, bg=_tok(palette_key, "panel"), bd=0)
        seq_inner.place(relx=0.5, rely=0.5, anchor="center")
        self._seq_inner = seq_inner

        self.up_btn = ctk.CTkButton(
            seq_inner,
            text="▲",
            width=HEIGHT_KEY_SM,
            height=HEIGHT_KEY_SM,
            corner_radius=RADIUS_SM,
            border_width=1,
            border_color=_tok(palette_key, "hairline"),
            fg_color="transparent",
            hover_color=_tok(palette_key, "recess"),
            text_color=_tok(palette_key, "text_muted"),
            font=(FONT_UI, FONT_SIZE_SM, FONT_WEIGHT_NORMAL),
            command=lambda: on_move_up(self),
        )
        self.up_btn.pack(side="left", padx=(0, 4))

        self.down_btn = ctk.CTkButton(
            seq_inner,
            text="▼",
            width=HEIGHT_KEY_SM,
            height=HEIGHT_KEY_SM,
            corner_radius=RADIUS_SM,
            border_width=1,
            border_color=_tok(palette_key, "hairline"),
            fg_color="transparent",
            hover_color=_tok(palette_key, "recess"),
            text_color=_tok(palette_key, "text_muted"),
            font=(FONT_UI, FONT_SIZE_SM, FONT_WEIGHT_NORMAL),
            command=lambda: on_move_down(self),
        )
        self.down_btn.pack(side="left")

        # Col 8: DEL minimalista
        self.del_cell = tk.Frame(self.body, bg=_tok(palette_key, "panel"), bd=0)
        self.del_cell.grid(row=0, column=8, sticky="nsew")
        self.remove_btn = tk.Label(
            self.del_cell,
            text="×",
            bg=_tok(palette_key, "panel"),
            fg=_tok(palette_key, "text_muted"),
            font=(FONT_UI, FONT_SIZE_MD, FONT_WEIGHT_NORMAL),
            cursor="hand2",
            anchor="center",
        )
        self.remove_btn.place(relx=0.5, rely=0.5, anchor="center", width=HEIGHT_KEY_SM, height=HEIGHT_KEY_SM)
        self.remove_btn.bind("<Button-1>", lambda _e: on_remove(self))
        self.remove_btn.bind("<Enter>", lambda _e: self.remove_btn.configure(fg=_tok(self._palette_key, "accent")))
        self.remove_btn.bind(
            "<Leave>",
            lambda _e: self.remove_btn.configure(fg=_tok(self._palette_key, "text_muted")),
        )

        # Clique para selecionar linha + hover
        self._hover_targets = (
            self.body,
            self.drag_handle,
            self.index_label,
            self.play_cell,
            self.name_label,
            self.duration_label,
            self.size_label,
            self.seq_cell,
            self._seq_inner,
            self.del_cell,
        )
        for w in self._hover_targets:
            w.bind("<Enter>", self._handle_enter, add="+")
            w.bind("<Leave>", self._handle_leave, add="+")
        for w in (self.body, self.index_label, self.name_label, self.duration_label, self.size_label):
            w.bind("<Button-1>", lambda _e: self._on_select(self), add="+")

    def apply_palette(self, palette_key: str) -> None:
        self._palette_key = palette_key
        self.hairline.configure(bg=_tok(palette_key, "hairline"))
        self.remove_btn.configure(fg=_tok(palette_key, "text_muted"))
        for btn in (self.up_btn, self.down_btn):
            btn.configure(
                border_color=_tok(palette_key, "hairline"),
                hover_color=_tok(palette_key, "recess"),
                text_color=_tok(palette_key, "text_muted"),
            )
        self._apply_visual_state()

    def _handle_enter(self, _event: object) -> None:
        self._is_hovered = True
        self._on_hover(self.track.path)
        if not self._is_dragging and not self._is_drop_target:
            self._apply_visual_state()

    def _handle_leave(self, _event: object) -> None:
        self._is_hovered = False
        self._on_hover(None)
        if not self._is_dragging and not self._is_drop_target:
            self._apply_visual_state()

    def set_drag_visual(self, dragging: bool = False, drop_target: bool = False) -> None:
        self._is_dragging = dragging
        self._is_drop_target = drop_target
        self._apply_visual_state()

    def _apply_visual_state(self) -> None:
        pk = self._palette_key
        panel = _tok(pk, "panel")
        hover_bg = _tok(pk, "panel_hover")
        accent = _tok(pk, "accent")
        accent_soft = _tok(pk, "accent_soft")
        accent_ink = _tok(pk, "accent_ink")
        text = _tok(pk, "text")
        muted = _tok(pk, "text_muted")
        border = _tok(pk, "border")
        bg_key = _tok(pk, "bg")

        if self._is_dragging or self._is_drop_target:
            row_bg = accent_soft
            marker_bg = accent
        elif self._is_selected:
            row_bg = accent_soft
            marker_bg = accent
        elif self._is_overflow:
            row_bg = accent_soft if self._is_hovered else panel
            marker_bg = accent
        else:
            row_bg = hover_bg if self._is_hovered else panel
            marker_bg = row_bg

        self.configure(bg=row_bg)
        self.body.configure(bg=row_bg)
        self.marker.configure(bg=marker_bg)
        self.play_cell.configure(bg=row_bg)
        self.seq_cell.configure(bg=row_bg)
        self._seq_inner.configure(bg=row_bg)
        self.del_cell.configure(bg=row_bg)
        self.remove_btn.configure(bg=row_bg)

        self.drag_handle.configure(bg=row_bg, fg=text if self._is_hovered else muted)
        self.index_label.configure(bg=row_bg, fg=accent if (self._is_overflow or self._is_selected) else muted)
        self.name_label.configure(bg=row_bg, fg=accent if self._is_overflow else text)
        self.duration_label.configure(bg=row_bg, fg=accent if self._is_overflow else text)
        self.size_label.configure(bg=row_bg, fg=muted)

        if self._is_playing:
            self.play_btn.configure(
                text="❚❚",
                fg_color=accent,
                hover_color=_tok(pk, "accent_hover"),
                border_color=accent,
                text_color=accent_ink,
            )
        elif self._is_paused:
            self.play_btn.configure(
                text="▶",
                fg_color=accent_soft,
                hover_color=accent_soft,
                border_color=accent,
                text_color=accent,
            )
        else:
            self.play_btn.configure(
                text="▶",
                fg_color=bg_key,
                hover_color=hover_bg,
                border_color=border,
                text_color=text,
            )

    def update_display(
        self,
        index: int,
        total_count: int,
        pad_width: int,
        is_selected: bool,
        is_overflow: bool,
        is_playing: bool,
        is_paused: bool,
    ) -> None:
        self._index = index
        self._is_selected = is_selected
        self._is_overflow = is_overflow
        self._is_playing = is_playing
        self._is_paused = is_paused
        self.index_label.configure(text=f"{index + 1:0{pad_width}d}")
        self._apply_visual_state()
        self.up_btn.configure(state="disabled" if index == 0 else "normal")
        self.down_btn.configure(state="disabled" if index >= total_count - 1 else "normal")


class MusicSorterApp(ctk.CTk):
    """MS-80 MusicSorter — Interface porcelana OP-1 Field & TP-7."""

    def __init__(self) -> None:
        super().__init__()

        self.config_data = load_config()
        self.theme_name: str = _normalize_palette_name(self.config_data.get("chassis_theme", DEFAULT_PALETTE))

        ctk.set_appearance_mode("light" if self.theme_name == "field" else "dark")
        ctk.set_default_color_theme("dark-blue")

        self.title("MS-80 // MUSICSORTER")
        self.geometry("1160x800")
        self.minsize(960, 640)
        self.configure(fg_color=_tok(self.theme_name, "bg"))

        # Estado da aplicação
        self.mode: str = "audio"
        self.tracks: list[Track] = []
        self.rows: list[TrackRow] = []
        self._selected_index: Optional[int] = None
        self.player = AudioPreviewPlayer()
        self.downloader = MusicDownloader()
        self._is_downloading = False
        self._is_exporting = False
        self._last_export_dir: Optional[str] = None
        self._clear_confirm_after_id: Optional[str] = None
        self._clear_armed = False
        self._has_placeholder = True
        self._capacity_level = "ok"
        self._last_status_text = "READY · ADICIONE MUSICAS OU BAIXE VIA SPOTIFY / YOUTUBE"
        self._last_status_level = "info"
        self._log_visible = False
        self._anim_after_id: Optional[str] = None
        self._anim_frame = 0
        self._engines_state: dict[str, bool] = {}

        # Drag-and-drop interno
        self._drag_source_idx: Optional[int] = None
        self._drag_target_idx: Optional[int] = None

        # Grupos de widgets para troca de acabamento FIELD <-> OP-XY
        self._bg_widgets: list[tk.Widget] = []
        self._hairline_widgets: list[tk.Widget] = []
        self._text_labels: list[tk.Label] = []
        self._muted_labels: list[tk.Label] = []
        self._header_labels: list[tk.Label] = []
        self._tactile_keys: list[TactileKey] = []
        self._encoders: list[EncoderTile] = []

        self._build_ui()
        self._update_capacity_ui()
        self._update_empty_state()
        self._check_engines_async()

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._anim_after_id = self.after(32, self._animation_tick)

    # ------------------------------------------------------------------
    # Helpers visuais baseados em tokens
    # ------------------------------------------------------------------
    def _make_bg_frame(self, master: tk.Misc) -> tk.Frame:
        fr = tk.Frame(master, bg=_tok(self.theme_name, "bg"), bd=0, highlightthickness=0)
        self._bg_widgets.append(fr)
        return fr

    def _make_hairline(self, master: tk.Misc) -> tk.Frame:
        line = tk.Frame(master, bg=_tok(self.theme_name, "hairline"), height=1, bd=0, highlightthickness=0)
        self._hairline_widgets.append(line)
        return line

    # ------------------------------------------------------------------
    # Construção da Interface (grid 8px estrito)
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        self._build_top_hardware_deck()
        self._build_capture_strip()
        self._build_action_keycaps()
        self._build_track_sequencer()
        self._build_status_strip()

    def _build_top_hardware_deck(self) -> None:
        pk = self.theme_name
        deck = self._make_bg_frame(self)
        deck.grid(row=0, column=0, padx=SPACE_2, pady=(SPACE_2, SPACE_1), sticky="ew")
        deck.grid_columnconfigure(0, weight=1)

        brand_row = self._make_bg_frame(deck)
        brand_row.grid(row=0, column=0, pady=(0, SPACE_1), sticky="ew")

        lbl_ms = tk.Label(
            brand_row,
            text="MS-80",
            bg=_tok(pk, "bg"),
            fg=_tok(pk, "text"),
            font=(FONT_UI, FONT_SIZE_LG, FONT_WEIGHT_BOLD),
        )
        lbl_ms.pack(side="left")
        self._text_labels.append(lbl_ms)

        self._brand_dot = tk.Label(
            brand_row,
            text=" ● ",
            bg=_tok(pk, "bg"),
            fg=_tok(pk, "accent"),
            font=(FONT_UI, FONT_SIZE_SM, FONT_WEIGHT_BOLD),
        )
        self._brand_dot.pack(side="left", pady=(2, 0))
        self._bg_widgets.append(self._brand_dot)

        lbl_sub = tk.Label(
            brand_row,
            text=spaced("MUSICSORTER · CD-R COMPOSER"),
            bg=_tok(pk, "bg"),
            fg=_tok(pk, "text_muted"),
            font=(FONT_UI, FONT_SIZE_SM, FONT_WEIGHT_NORMAL),
        )
        lbl_sub.pack(side="left", pady=(2, 0))
        self._muted_labels.append(lbl_sub)

        lbl_hint = tk.Label(
            brand_row,
            text=spaced("OP-1 FIELD · TP-7"),
            bg=_tok(pk, "bg"),
            fg=_tok(pk, "text_muted"),
            font=(FONT_UI, FONT_SIZE_SM, FONT_WEIGHT_NORMAL),
        )
        lbl_hint.pack(side="right", pady=(2, 0))
        self._muted_labels.append(lbl_hint)

        # Faixa horizontal unificada: Speaker | Compact OLED | 4 Encoders
        module_strip = self._make_bg_frame(deck)
        module_strip.grid(row=1, column=0, sticky="ew")
        module_strip.grid_columnconfigure(1, weight=1)

        self.speaker_tile = SculptedSpeakerTile(
            module_strip,
            width=WIDTH_SPEAKER,
            height=HEIGHT_DECK,
            palette_key=pk,
        )
        self.speaker_tile.grid(row=0, column=0, padx=(0, SPACE_1), sticky="ns")

        self.oled = CompactOLEDDeck(module_strip, height=HEIGHT_DECK, palette_key=pk)
        self.oled.grid(row=0, column=1, padx=(0, SPACE_1), sticky="ew")

        enc_group = self._make_bg_frame(module_strip)
        enc_group.grid(row=0, column=2, sticky="e")

        self.mode_encoder = EncoderTile(
            enc_group,
            label="MODE",
            value=MODE_AUDIO_LABEL,
            cap_color_key="knob_navy",
            width=WIDTH_ENCODER,
            height=HEIGHT_DECK,
            palette_key=pk,
            command=self._toggle_mode_from_encoder,
            initial_angle=-35.0,
        )
        self.mode_encoder.pack(side="left", padx=(0, SPACE_1))

        self.tracks_encoder = EncoderTile(
            enc_group,
            label="TRACKS",
            value="00 TRK",
            cap_color_key="knob_tan",
            width=WIDTH_ENCODER,
            height=HEIGHT_DECK,
            palette_key=pk,
            command=self._on_tracks_encoder_click,
            initial_angle=15.0,
        )
        self.tracks_encoder.pack(side="left", padx=(0, SPACE_1))

        self.status_encoder = EncoderTile(
            enc_group,
            label="LEVEL",
            value="0.0%",
            cap_color_key="knob_gray",
            width=WIDTH_ENCODER,
            height=HEIGHT_DECK,
            palette_key=pk,
            command=self._on_status_encoder_click,
            initial_angle=-120.0,
        )
        self.status_encoder.pack(side="left", padx=(0, SPACE_1))

        self.theme_encoder = EncoderTile(
            enc_group,
            label="FINISH",
            value="FIELD" if pk == "field" else "XY",
            cap_color_key="knob_orange",
            width=WIDTH_ENCODER,
            height=HEIGHT_DECK,
            palette_key=pk,
            command=self._toggle_theme_from_encoder,
            initial_angle=-30.0 if pk == "field" else 30.0,
        )
        self.theme_encoder.pack(side="left")
        self._encoders.extend([self.mode_encoder, self.tracks_encoder, self.status_encoder, self.theme_encoder])

    def _build_capture_strip(self) -> None:
        pk = self.theme_name
        wrap = self._make_bg_frame(self)
        wrap.grid(row=1, column=0, padx=SPACE_2, pady=(0, SPACE_1), sticky="ew")
        wrap.grid_columnconfigure(0, weight=1)

        self._make_hairline(wrap).grid(row=0, column=0, pady=(0, SPACE_1), sticky="ew")

        legend_row = self._make_bg_frame(wrap)
        legend_row.grid(row=1, column=0, pady=(0, SPACE_1), sticky="ew")
        legend_row.grid_columnconfigure(0, weight=1)

        lbl_cap = tk.Label(
            legend_row,
            text=spaced("01 // CAPTURE · SPOTIFY / YOUTUBE"),
            bg=_tok(pk, "bg"),
            fg=_tok(pk, "text_muted"),
            font=(FONT_UI, FONT_SIZE_SM, FONT_WEIGHT_NORMAL),
            anchor="w",
        )
        lbl_cap.grid(row=0, column=0, sticky="w")
        self._muted_labels.append(lbl_cap)

        self.dl_engine_badge = tk.Label(
            legend_row,
            text=spaced("SCANNING..."),
            bg=_tok(pk, "bg"),
            fg=_tok(pk, "text_muted"),
            font=(FONT_UI, FONT_SIZE_SM, FONT_WEIGHT_NORMAL),
            anchor="e",
        )
        self.dl_engine_badge.grid(row=0, column=1, sticky="e")

        row = self._make_bg_frame(wrap)
        row.grid(row=2, column=0, pady=(0, SPACE_1), sticky="ew")
        row.grid_columnconfigure(0, weight=1)

        # Input rebaixado porcelana (zero bloco preto)
        self.entry_outer = tk.Frame(
            row,
            bg=_tok(pk, "recess"),
            highlightbackground=_tok(pk, "border"),
            highlightthickness=1,
            height=HEIGHT_KEY,
            bd=0,
        )
        self.entry_outer.grid(row=0, column=0, padx=(0, SPACE_1), sticky="ew")
        self.entry_outer.pack_propagate(False)

        self.download_entry = tk.Entry(
            self.entry_outer,
            bg=_tok(pk, "recess"),
            fg=_tok(pk, "text_muted"),
            insertbackground=_tok(pk, "accent"),
            relief="flat",
            bd=0,
            font=(FONT_UI, FONT_SIZE_MD, FONT_WEIGHT_NORMAL),
        )
        self.download_entry.pack(fill="both", expand=True, padx=SPACE_1)
        self.download_entry.insert(0, URL_PLACEHOLDER)
        self.download_entry.bind("<FocusIn>", self._on_entry_focus_in)
        self.download_entry.bind("<FocusOut>", self._on_entry_focus_out)
        self.download_entry.bind("<Return>", lambda _e: self._on_download_button())

        self.format_key = TactileCycleKey(
            row,
            values=["mp3", "wav", "flac", "m4a"],
            initial=str(self.config_data.get("download_format", "mp3")),
            width=64,
            height=HEIGHT_KEY,
            palette_key=pk,
            on_change=lambda _v: self._on_download_pref_change(),
        )
        self.format_key.grid(row=0, column=1, padx=(0, SPACE_1))
        self._tactile_keys.append(self.format_key)

        self.bitrate_key = TactileCycleKey(
            row,
            values=["320k", "192k", "128k", "auto"],
            initial=str(self.config_data.get("download_bitrate", "320k")),
            width=64,
            height=HEIGHT_KEY,
            palette_key=pk,
            on_change=lambda _v: self._on_download_pref_change(),
        )
        self.bitrate_key.grid(row=0, column=2, padx=(0, SPACE_1))
        self._tactile_keys.append(self.bitrate_key)

        engine_val = str(self.config_data.get("download_engine", "auto"))
        self.engine_key = TactileCycleKey(
            row,
            values=["auto", "yt-dlp"],
            initial="yt-dlp" if engine_val == "yt-dlp" else "auto",
            width=72,
            height=HEIGHT_KEY,
            palette_key=pk,
            display_map={"auto": "AUTO", "yt-dlp": "YT-DLP"},
            on_change=lambda _v: self._on_download_pref_change(),
        )
        self.engine_key.grid(row=0, column=3, padx=(0, SPACE_1))
        self._tactile_keys.append(self.engine_key)

        self.dl_folder_btn = TactileKey(
            row,
            text="DIR",
            width=56,
            height=HEIGHT_KEY,
            palette_key=pk,
            command=self._on_pick_download_dir,
        )
        self.dl_folder_btn.grid(row=0, column=4, padx=(0, SPACE_1))
        self.dl_folder_btn.bind(
            "<Enter>",
            lambda _e: self._set_status(f"DIR · {self._get_download_dir()}", "info", False),
            add="+",
        )
        self.dl_folder_btn.bind("<Leave>", lambda _e: self._restore_status(), add="+")
        self._tactile_keys.append(self.dl_folder_btn)

        self.download_btn = TactileKey(
            row,
            text="BAIXAR",
            width=112,
            height=HEIGHT_KEY,
            palette_key=pk,
            command=self._on_download_button,
            dot_color=_tok(pk, "accent"),
        )
        self.download_btn.grid(row=0, column=5)
        self._tactile_keys.append(self.download_btn)

        # Sub-linha: AUTO-ADD + progresso tonal + status + LOG
        sub = self._make_bg_frame(wrap)
        sub.grid(row=3, column=0, sticky="ew")
        sub.grid_columnconfigure(2, weight=1)

        self.auto_add_var = tk.BooleanVar(value=bool(self.config_data.get("auto_add_downloaded", True)))
        self.auto_add_chk = ctk.CTkCheckBox(
            sub,
            text=spaced("AUTO-ADD"),
            variable=self.auto_add_var,
            command=self._on_download_pref_change,
            font=(FONT_UI, FONT_SIZE_SM, FONT_WEIGHT_NORMAL),
            text_color=_tok(pk, "text_muted"),
            fg_color=_tok(pk, "accent"),
            hover_color=_tok(pk, "accent_hover"),
            border_color=_tok(pk, "border"),
            checkmark_color=_tok(pk, "accent_ink"),
            corner_radius=RADIUS_SM,
            border_width=1,
            checkbox_width=16,
            checkbox_height=16,
            width=120,
        )
        self.auto_add_chk.grid(row=0, column=0, padx=(0, SPACE_1), sticky="w")

        self.dl_progress_track = TonalProgressTrack(sub, width=128, height=SPACE_1, palette_key=pk)
        self.dl_progress_track.grid(row=0, column=1, padx=(0, SPACE_1), sticky="w")

        self.dl_status_label = tk.Label(
            sub,
            text=spaced("SPOTIFY & YOUTUBE READY"),
            bg=_tok(pk, "bg"),
            fg=_tok(pk, "text_muted"),
            font=(FONT_UI, FONT_SIZE_SM, FONT_WEIGHT_NORMAL),
            anchor="w",
        )
        self.dl_status_label.grid(row=0, column=2, sticky="ew")
        self._muted_labels.append(self.dl_status_label)

        self.log_toggle_btn = TactileKey(
            sub,
            text="LOG",
            width=64,
            height=HEIGHT_KEY_SM,
            palette_key=pk,
            command=self._toggle_log,
        )
        self.log_toggle_btn.grid(row=0, column=3, padx=(SPACE_1, 0), sticky="e")
        self._tactile_keys.append(self.log_toggle_btn)

        self.log_wrap = tk.Frame(
            wrap,
            bg=_tok(pk, "recess"),
            highlightbackground=_tok(pk, "border"),
            highlightthickness=1,
            bd=0,
        )
        self.log_textbox = tk.Text(
            self.log_wrap,
            height=6,
            bg=_tok(pk, "recess"),
            fg=_tok(pk, "text_muted"),
            relief="flat",
            bd=0,
            font=(FONT_UI, FONT_SIZE_SM, FONT_WEIGHT_NORMAL),
            wrap="word",
            padx=SPACE_1,
            pady=SPACE_1,
        )
        self.log_textbox.pack(fill="both", expand=True)
        self.log_textbox.configure(state="disabled")

    def _build_action_keycaps(self) -> None:
        pk = self.theme_name
        wrap = self._make_bg_frame(self)
        wrap.grid(row=2, column=0, padx=SPACE_2, pady=(0, SPACE_1), sticky="ew")
        wrap.grid_columnconfigure(0, weight=1)

        self._make_hairline(wrap).grid(row=0, column=0, pady=(0, SPACE_1), sticky="ew")

        bar = self._make_bg_frame(wrap)
        bar.grid(row=1, column=0, sticky="ew")
        bar.grid_columnconfigure(1, weight=1)

        left = self._make_bg_frame(bar)
        left.grid(row=0, column=0, sticky="w")

        for text, width, cmd, store_clear in (
            ("+ MUSICAS", 120, self._on_add_files, False),
            ("+ PASTA", 96, self._on_add_folder, False),
            ("LIMPAR", 96, self._on_clear_list, True),
        ):
            key = TactileKey(left, text=text, width=width, height=HEIGHT_KEY, palette_key=pk, command=cmd)
            key.pack(side="left", padx=(0, SPACE_1))
            self._tactile_keys.append(key)
            if store_clear:
                self.clear_btn = key

        right = self._make_bg_frame(bar)
        right.grid(row=0, column=2, sticky="e")

        for text, width, cmd in (
            ("ABRIR", 80, self._on_open_project),
            ("SALVAR", 88, self._on_save_project),
            (".TXT", 64, self._on_export_txt),
            (".M3U", 64, self._on_export_m3u),
        ):
            key = TactileKey(right, text=text, width=width, height=HEIGHT_KEY, palette_key=pk, command=cmd)
            key.pack(side="left", padx=(0, SPACE_1))
            self._tactile_keys.append(key)

        self.export_folder_btn = TactileKey(
            right,
            text="EXPORTAR",
            width=128,
            height=HEIGHT_KEY,
            palette_key=pk,
            command=self._on_export_folder,
            dot_color=_tok(pk, "accent"),
        )
        self.export_folder_btn.pack(side="left")
        self._tactile_keys.append(self.export_folder_btn)

    def _build_track_sequencer(self) -> None:
        """02 // TRACK SEQUENCER estilo tela de arquivos TP-7 (porcelana + hairlines + grid fixa)."""
        pk = self.theme_name
        panel = _tok(pk, "panel")
        hairline = _tok(pk, "hairline")
        muted = _tok(pk, "text_muted")

        section = self._make_bg_frame(self)
        section.grid(row=3, column=0, padx=SPACE_2, pady=(0, SPACE_2), sticky="nsew")
        section.grid_columnconfigure(0, weight=1)
        section.grid_rowconfigure(1, weight=1)

        # Label de seção em caixa alta com tracking largo
        sec_lbl = tk.Label(
            section,
            text=spaced("02 // TRACK SEQUENCER"),
            bg=_tok(pk, "bg"),
            fg=muted,
            font=(FONT_UI, FONT_SIZE_SM, FONT_WEIGHT_NORMAL),
            anchor="w",
        )
        sec_lbl.grid(row=0, column=0, pady=(0, SPACE_1), sticky="w")
        self._muted_labels.append(sec_lbl)

        # Cartão único em porcelana (ZERO fundo preto grande)
        self.sequencer_card = ctk.CTkFrame(
            section,
            fg_color=panel,
            corner_radius=RADIUS_MD,
            border_width=1,
            border_color=hairline,
        )
        self.sequencer_card.grid(row=1, column=0, sticky="nsew")
        self.sequencer_card.grid_columnconfigure(0, weight=1)
        self.sequencer_card.grid_rowconfigure(2, weight=1)

        # Cabeçalho de colunas — alinhado EXATAMENTE com TrackRow via TRACK_COLS
        self.header_wrap = tk.Frame(self.sequencer_card, bg=panel, height=HEIGHT_HEADER, bd=0, highlightthickness=0)
        self.header_wrap.grid(row=0, column=0, padx=SPACE_1, pady=(SPACE_1 // 2, 0), sticky="ew")
        self.header_wrap.grid_columnconfigure(0, weight=1)

        self.track_header = tk.Frame(self.header_wrap, bg=panel, height=HEIGHT_HEADER, bd=0, highlightthickness=0)
        self.track_header.grid(row=0, column=0, sticky="ew", padx=(0, TRACK_COLS.scrollbar_gutter))
        self.track_header.grid_propagate(False)
        self.track_header.grid_rowconfigure(0, weight=1)
        _apply_track_grid(self.track_header)

        for col, title, anchor, padx in (
            (0, "", "center", 0),
            (1, "⠿", "center", 0),
            (2, spaced("NO"), "center", 0),
            (3, spaced("AUD"), "center", 0),
            (4, spaced("TRACK"), "w", SPACE_1),
            (5, spaced("TIME"), "e", SPACE_1),
            (6, spaced("SIZE"), "e", SPACE_1),
            (7, spaced("SEQ"), "center", 0),
            (8, spaced("DEL"), "center", 0),
        ):
            lbl = tk.Label(
                self.track_header,
                text=title,
                bg=panel,
                fg=muted,
                font=(FONT_UI, FONT_SIZE_SM, FONT_WEIGHT_NORMAL),
                anchor=anchor,
                padx=padx,
            )
            lbl.grid(row=0, column=col, sticky="nsew")
            self._header_labels.append(lbl)

        self.header_hairline = tk.Frame(self.sequencer_card, bg=hairline, height=1, bd=0, highlightthickness=0)
        self.header_hairline.grid(row=1, column=0, padx=SPACE_1, sticky="ew")
        self._hairline_widgets.append(self.header_hairline)

        # Viewport compartilhado para scroll_frame + empty_frame centralizado
        self.list_viewport = tk.Frame(self.sequencer_card, bg=panel, bd=0, highlightthickness=0)
        self.list_viewport.grid(row=2, column=0, padx=SPACE_1, pady=(0, SPACE_1), sticky="nsew")
        self.list_viewport.grid_columnconfigure(0, weight=1)
        self.list_viewport.grid_rowconfigure(0, weight=1)

        self.scroll_frame = ctk.CTkScrollableFrame(
            self.list_viewport,
            fg_color=panel,
            corner_radius=0,
            scrollbar_button_color=_tok(pk, "scroll"),
            scrollbar_button_hover_color=_tok(pk, "scroll_hover"),
        )
        self.scroll_frame.grid(row=0, column=0, sticky="nsew")

        # Sincroniza gutter do cabeçalho com a largura real do inner frame (alinhamento pixel-a-pixel em qualquer DPI)
        self.scroll_frame.bind("<Configure>", self._sync_header_gutter, add="+")
        self.list_viewport.bind("<Configure>", self._sync_header_gutter, add="+")

        # Empty state centralizado com padding, sem corte em qualquer largura
        self.empty_frame = tk.Frame(self.list_viewport, bg=panel, padx=SPACE_3, pady=SPACE_3, bd=0)
        self.empty_dots = LEDDotRow(self.empty_frame, count=7, active_index=3, palette_key=pk, surface_key="panel")
        self.empty_dots.pack(pady=(0, SPACE_2))

        self.empty_title = tk.Label(
            self.empty_frame,
            text=spaced("NO TRACKS LOADED"),
            bg=panel,
            fg=_tok(pk, "text"),
            font=(FONT_UI, FONT_SIZE_MD, FONT_WEIGHT_NORMAL),
        )
        self.empty_title.pack(pady=(0, SPACE_1))

        self.empty_hint = tk.Label(
            self.empty_frame,
            text=spaced("ADD FILES · FOLDER · CAPTURE LINK"),
            bg=panel,
            fg=muted,
            font=(FONT_UI, FONT_SIZE_SM, FONT_WEIGHT_NORMAL),
        )
        self.empty_hint.pack()

    def _sync_header_gutter(self, _event: object = None) -> None:
        try:
            canvas = self.scroll_frame._parent_canvas  # type: ignore[attr-defined]
            vp_w = self.list_viewport.winfo_width()
            cv_w = canvas.winfo_width()
            if vp_w > 100 and cv_w > 100:
                gutter = max(0, vp_w - cv_w)
                self.track_header.grid_configure(padx=(0, gutter))
        except Exception:
            pass

    def _build_status_strip(self) -> None:
        pk = self.theme_name
        self.status_top_seam = self._make_hairline(self)
        self.status_top_seam.grid(row=4, column=0, sticky="ew")

        self.status_bar = tk.Frame(
            self,
            bg=_tok(pk, "panel"),
            height=HEIGHT_STATUS,
            bd=0,
            highlightthickness=0,
        )
        self.status_bar.grid(row=5, column=0, sticky="ew")
        self.status_bar.grid_propagate(False)
        self.status_bar.grid_columnconfigure(1, weight=1)

        self.status_dot = tk.Label(
            self.status_bar,
            text="●",
            bg=_tok(pk, "panel"),
            fg=_tok(pk, "accent"),
            font=(FONT_UI, FONT_SIZE_SM, FONT_WEIGHT_NORMAL),
            width=3,
        )
        self.status_dot.grid(row=0, column=0, padx=(SPACE_2, 0))

        self.status_label = tk.Label(
            self.status_bar,
            text=self._last_status_text,
            bg=_tok(pk, "panel"),
            fg=_tok(pk, "text_muted"),
            font=(FONT_UI, FONT_SIZE_SM, FONT_WEIGHT_NORMAL),
            anchor="w",
        )
        self.status_label.grid(row=0, column=1, padx=(0, SPACE_1), sticky="ew")

        self.open_export_btn = TactileKey(
            self.status_bar,
            text="ABRIR PASTA",
            width=120,
            height=HEIGHT_KEY_SM,
            palette_key=pk,
            command=self._on_open_export_dir,
            dot_color=_tok(pk, "accent"),
            surface_key="panel",
        )

    # ------------------------------------------------------------------
    # Placeholder seguro do tk.Entry
    # ------------------------------------------------------------------
    def _on_entry_focus_in(self, _event: object) -> None:
        if self._has_placeholder:
            self.download_entry.delete(0, "end")
            self.download_entry.configure(fg=_tok(self.theme_name, "text"))
            self._has_placeholder = False

    def _on_entry_focus_out(self, _event: object) -> None:
        if not self.download_entry.get().strip():
            self._restore_placeholder()

    def _restore_placeholder(self) -> None:
        self.download_entry.delete(0, "end")
        self.download_entry.insert(0, URL_PLACEHOLDER)
        self.download_entry.configure(fg=_tok(self.theme_name, "text_muted"))
        self._has_placeholder = True

    def _get_query_text(self) -> str:
        if self._has_placeholder:
            return ""
        return self.download_entry.get().strip()

    # ------------------------------------------------------------------
    # Encoders & Troca de Paleta (FIELD <-> XY)
    # ------------------------------------------------------------------
    def _toggle_mode_from_encoder(self) -> None:
        self.mode = "data" if self.mode == "audio" else "audio"
        self.mode_encoder.rotate_by(70.0 if self.mode == "data" else -70.0)
        self.mode_encoder.set_value(MODE_DATA_LABEL if self.mode == "data" else MODE_AUDIO_LABEL)
        self._update_capacity_ui()
        self._refresh_rows()
        if self.mode == "audio":
            self._set_status("MODE · CD DE AUDIO (LIMITE 80:00 MIN)", "info")
        else:
            self._set_status("MODE · CD DE DADOS / MP3 (LIMITE 700.0 MB)", "info")

    def _on_tracks_encoder_click(self) -> None:
        self.tracks_encoder.rotate_by(45.0)
        if not self.tracks:
            self._set_status("TRACKS · NENHUMA FAIXA CARREGADA", "info")
            return
        stats = calculate_capacity(self.tracks, self.mode)
        if stats.overflow_first_index is not None:
            self._set_status(
                f"OVERFLOW · {stats.overflow_tracks_count} FAIXA(S) A PARTIR DA {stats.overflow_first_index + 1:02d}",
                "warn",
            )
            try:
                canvas = self.scroll_frame._parent_canvas  # type: ignore[attr-defined]
                ratio = max(0.0, min(1.0, stats.overflow_first_index / max(1, len(self.tracks))))
                canvas.yview_moveto(ratio)
            except Exception:
                pass
        else:
            self._set_status(f"TRACKS · {len(self.tracks)} FAIXA(S) DENTRO DO LIMITE", "ok")

    def _on_status_encoder_click(self) -> None:
        self.status_encoder.rotate_by(35.0)
        stats = calculate_capacity(self.tracks, self.mode)
        self._set_status(
            f"LEVEL · {stats.percent:.1f}% OCUPADO ({self.oled.remaining_text})",
            "error" if stats.status_level == "over" else ("warn" if stats.status_level == "warn" else "ok"),
        )

    def _toggle_theme_from_encoder(self) -> None:
        self.theme_name = "xy" if self.theme_name == "field" else "field"
        self.config_data["chassis_theme"] = self.theme_name
        save_config(self.config_data)
        self.theme_encoder.nudge_angle(30.0 if self.theme_name == "xy" else -30.0)
        self.theme_encoder.set_value("FIELD" if self.theme_name == "field" else "XY")
        self._apply_palette()
        label = "PORCELANA (FIELD)" if self.theme_name == "field" else "CARVAO FOSCO (XY)"
        self._set_status(f"FINISH · {label}", "info")

    def _apply_palette(self) -> None:
        pk = self.theme_name
        bg = _tok(pk, "bg")
        panel = _tok(pk, "panel")
        recess = _tok(pk, "recess")
        hairline = _tok(pk, "hairline")
        border = _tok(pk, "border")
        text = _tok(pk, "text")
        muted = _tok(pk, "text_muted")
        accent = _tok(pk, "accent")

        ctk.set_appearance_mode("light" if pk == "field" else "dark")
        self.configure(fg_color=bg)

        for fr in self._bg_widgets:
            fr.configure(bg=bg)
        self._brand_dot.configure(fg=accent)
        for line in self._hairline_widgets:
            line.configure(bg=hairline)
        for lbl in self._text_labels:
            lbl.configure(bg=bg, fg=text)
        for lbl in self._muted_labels:
            lbl.configure(bg=bg, fg=muted)

        self.speaker_tile.apply_palette(pk)
        self.oled.apply_palette(pk)
        self.dl_progress_track.apply_palette(pk)
        for enc in self._encoders:
            enc.apply_palette(pk)
        for key in self._tactile_keys:
            key.apply_palette(pk)

        self.entry_outer.configure(bg=recess, highlightbackground=border)
        self.download_entry.configure(
            bg=recess,
            fg=muted if self._has_placeholder else text,
            insertbackground=accent,
        )
        self.auto_add_chk.configure(
            text_color=muted,
            fg_color=accent,
            hover_color=_tok(pk, "accent_hover"),
            border_color=border,
            checkmark_color=_tok(pk, "accent_ink"),
        )
        self.log_wrap.configure(bg=recess, highlightbackground=border)
        self.log_textbox.configure(bg=recess, fg=muted)

        self.sequencer_card.configure(fg_color=panel, border_color=hairline)
        self.header_wrap.configure(bg=panel)
        self.track_header.configure(bg=panel)
        for lbl in self._header_labels:
            lbl.configure(bg=panel, fg=muted)

        self.list_viewport.configure(bg=panel)
        self.scroll_frame.configure(
            fg_color=panel,
            scrollbar_button_color=_tok(pk, "scroll"),
            scrollbar_button_hover_color=_tok(pk, "scroll_hover"),
        )
        self.empty_frame.configure(bg=panel)
        self.empty_dots.apply_palette(pk)
        self.empty_title.configure(bg=panel, fg=text)
        self.empty_hint.configure(bg=panel, fg=muted)

        self.status_bar.configure(bg=panel)
        self.status_dot.configure(bg=panel)
        self.status_label.configure(bg=panel)
        self.open_export_btn.apply_palette(pk)

        for row in self.rows:
            row.apply_palette(pk)

        if self._engines_state:
            self._apply_engine_status(self._engines_state)
        self._restore_status()

    # ------------------------------------------------------------------
    # Barra de Status
    # ------------------------------------------------------------------
    def _set_status(self, message: str, level: str = "info", remember: bool = True) -> None:
        pk = self.theme_name
        accent = _tok(pk, "accent")
        text = _tok(pk, "text")
        muted = _tok(pk, "text_muted")
        dot_color = accent if level in ("warn", "error") else (text if level == "ok" else muted)
        fg_color = accent if level == "error" else (text if level in ("ok", "warn") else muted)
        if remember:
            self._last_status_text = message
            self._last_status_level = level
        self.status_dot.configure(fg=dot_color)
        self.status_label.configure(text=message.upper(), fg=fg_color)

    def _restore_status(self) -> None:
        self._set_status(self._last_status_text, self._last_status_level, remember=False)

    def _on_hover_path(self, path: Optional[str]) -> None:
        if path:
            self._set_status(path, level="info", remember=False)
        else:
            self._restore_status()

    # ------------------------------------------------------------------
    # Preferências e Motores de Download
    # ------------------------------------------------------------------
    def _get_download_dir(self) -> str:
        return str(
            self.config_data.get(
                "download_dir",
                os.path.join(os.path.expanduser("~"), "Music", "MusicSorter_Downloads"),
            )
        )

    def _on_download_pref_change(self, _value: object = None) -> None:
        self.config_data["download_format"] = self.format_key.get()
        self.config_data["download_bitrate"] = self.bitrate_key.get()
        self.config_data["download_engine"] = self.engine_key.get()
        self.config_data["auto_add_downloaded"] = bool(self.auto_add_var.get())
        self.config_data["chassis_theme"] = self.theme_name
        save_config(self.config_data)

    def _on_pick_download_dir(self) -> None:
        current = self._get_download_dir()
        initial = current if os.path.isdir(current) else os.path.expanduser("~")
        chosen = filedialog.askdirectory(title="Escolher pasta de downloads", initialdir=initial)
        if not chosen:
            return
        norm = os.path.normpath(os.path.abspath(chosen))
        self.config_data["download_dir"] = norm
        save_config(self.config_data)
        self._set_status(f"DIR · {norm}", "ok")

    def _check_engines_async(self) -> None:
        def worker() -> None:
            engines = get_available_engines()
            self.after(0, lambda: self._apply_engine_status(engines))

        threading.Thread(target=worker, daemon=True).start()

    def _apply_engine_status(self, engines: dict[str, bool]) -> None:
        self._engines_state = dict(engines)
        pk = self.theme_name
        has_spotdl = engines.get("spotdl", False)
        has_ytdlp = engines.get("yt-dlp", False)
        self.dl_engine_badge.configure(bg=_tok(pk, "bg"))
        if has_spotdl and has_ytdlp:
            self.dl_engine_badge.configure(text=spaced("● SPOTDL + YT-DLP"), fg=_tok(pk, "text"))
            self.dl_status_label.configure(text=spaced("SPOTIFY & YOUTUBE ONLINE"), fg=_tok(pk, "text_muted"))
        elif has_spotdl:
            self.dl_engine_badge.configure(text=spaced("● SPOTDL"), fg=_tok(pk, "text"))
            self.dl_status_label.configure(text=spaced("SPOTDL ONLINE"), fg=_tok(pk, "text_muted"))
        elif has_ytdlp:
            self.dl_engine_badge.configure(text=spaced("● YT-DLP"), fg=_tok(pk, "accent"))
            self.dl_status_label.configure(text=spaced("YT-DLP DETECTADO"), fg=_tok(pk, "text_muted"))
        else:
            self.dl_engine_badge.configure(text=spaced("○ NO ENGINE"), fg=_tok(pk, "accent"))
            self.dl_status_label.configure(text=spaced("MOTORES NAO ENCONTRADOS"), fg=_tok(pk, "accent"))

    def _toggle_log(self) -> None:
        self._log_visible = not self._log_visible
        if self._log_visible:
            self.log_wrap.grid(row=4, column=0, pady=(SPACE_1, 0), sticky="ew")
            self.log_toggle_btn.set_text("HIDE")
        else:
            self.log_wrap.grid_forget()
            self.log_toggle_btn.set_text("LOG")

    def _append_log(self, line: str) -> None:
        self.log_textbox.configure(state="normal")
        self.log_textbox.insert("end", line + "\n")
        self.log_textbox.see("end")
        self.log_textbox.configure(state="disabled")

    def _clear_log(self) -> None:
        self.log_textbox.configure(state="normal")
        self.log_textbox.delete("1.0", "end")
        self.log_textbox.configure(state="disabled")

    # ------------------------------------------------------------------
    # Download Integrado (Spotify / YouTube)
    # ------------------------------------------------------------------
    def _on_download_button(self) -> None:
        if self._is_downloading:
            self.downloader.cancel()
            self.dl_status_label.configure(text=spaced("CANCELANDO..."), fg=_tok(self.theme_name, "accent"))
            self._set_status("CANCEL · ENCERRANDO DOWNLOAD...", "warn")
            return

        query = self._get_query_text()
        if not query:
            self._set_status("Cole um link do Spotify/YouTube ou digite o nome da música.", "warn")
            self.download_entry.focus_set()
            return

        req = DownloadRequest(
            query=query,
            output_dir=self._get_download_dir(),
            audio_format=self.format_key.get(),
            bitrate=self.bitrate_key.get(),
            engine=self.engine_key.get(),
        )

        self._is_downloading = True
        self._clear_log()
        self.download_btn.set_text("PARAR")
        self.download_entry.configure(state="disabled")
        self.dl_progress_track.start_indeterminate()
        self.dl_status_label.configure(text=spaced("PREPARANDO..."), fg=_tok(self.theme_name, "text"))
        self._set_status(f"CAPTURE · BAIXANDO EM {req.output_dir}", "info")
        self.oled.set_activity(is_playing=self.player.state == "playing", is_downloading=True)

        def worker() -> None:
            result = self.downloader.download(
                req,
                on_log=lambda line: self.after(0, self._append_log, line),
                on_progress=lambda done, total, summary: self.after(
                    0, self._on_download_progress, done, total, summary
                ),
            )
            self.after(0, self._on_download_finished, result)

        threading.Thread(target=worker, daemon=True).start()

    def _on_download_progress(self, done: int, total: int, summary: str) -> None:
        if total > 0:
            ratio = min(1.0, max(0.0, done / total))
            self.dl_progress_track.set_progress(ratio)
            text = f"{done}/{total} · {summary}"
        else:
            text = f"{done} DONE · {summary}" if done > 0 else summary
        self.dl_status_label.configure(text=text.upper(), fg=_tok(self.theme_name, "text"))

    def _on_download_finished(self, result: DownloadResult) -> None:
        self._is_downloading = False
        self.dl_progress_track.stop()
        self.dl_progress_track.set_progress(1.0 if result.success else 0.0)
        self.download_btn.set_text("BAIXAR")
        self.download_entry.configure(state="normal")
        self.oled.set_activity(is_playing=self.player.state == "playing", is_downloading=False)

        if result.cancelled:
            self.dl_status_label.configure(text=spaced("CANCELADO"), fg=_tok(self.theme_name, "text_muted"))
            self._set_status(result.message, "warn")
            return

        if not result.success:
            self.dl_status_label.configure(text=result.message.upper(), fg=_tok(self.theme_name, "accent"))
            self._set_status(f"{result.message} (ABRA LOG)", "error")
            if not self._log_visible:
                self._toggle_log()
            return

        self._restore_placeholder()
        if self.auto_add_var.get() and result.files:
            added, skipped = self._add_file_paths(result.files, report_status=False)
            summary = f"{result.message} {added} adicionada(s)."
            if skipped:
                summary += f" ({skipped} ignorada(s))"
            self.dl_status_label.configure(text=summary.upper(), fg=_tok(self.theme_name, "text"))
            self._set_status(summary, "ok")
        else:
            self.dl_status_label.configure(text=result.message.upper(), fg=_tok(self.theme_name, "text"))
            self._set_status(f"{result.message} Salvas em: {self._get_download_dir()}", "ok")

    # ------------------------------------------------------------------
    # Atualização do OLED e Encoders
    # ------------------------------------------------------------------
    def _update_capacity_ui(self) -> None:
        stats = calculate_capacity(self.tracks, self.mode)
        self._capacity_level = stats.status_level
        pk = self.theme_name

        if stats.mode == "audio":
            main_val = format_duration(stats.used)
            limit_lbl = f"/ {format_duration(AUDIO_CD_LIMIT_SEC)} MIN"
            secondary_lbl = format_size_mb(stats.total_size_bytes)
            if stats.status_level == "over":
                over_str = format_duration(stats.overflow)
                extra_word = "FAIXA" if stats.overflow_tracks_count == 1 else "FAIXAS"
                rem_text = f"EXCEDEU {over_str} · {stats.overflow_tracks_count} {extra_word}"
            else:
                rem_text = f"LIVRE {format_duration(stats.remaining)}"
        else:
            main_val = format_size_mb(int(stats.used)).replace(" MB", "")
            limit_lbl = f"/ {format_size_mb(DATA_CD_LIMIT_BYTES)}"
            secondary_lbl = f"{format_duration(stats.total_duration_sec)} MIN"
            if stats.status_level == "over":
                over_str = format_size_mb(int(stats.overflow))
                extra_word = "FAIXA" if stats.overflow_tracks_count == 1 else "FAIXAS"
                rem_text = f"EXCEDEU {over_str} · {stats.overflow_tracks_count} {extra_word}"
            else:
                rem_text = f"LIVRE {format_size_mb(int(stats.remaining))}"

        self.oled.update_state(
            mode=stats.mode,
            percent=stats.percent,
            status_level=stats.status_level,
            main_value=main_val,
            limit_label=limit_lbl,
            secondary_label=secondary_lbl,
            track_count=stats.track_count,
            remaining_text=rem_text,
            is_playing=self.player.state == "playing",
            is_downloading=self._is_downloading,
        )

        self.tracks_encoder.set_value(f"{stats.track_count:02d} TRK")
        lvl_color = _tok(pk, "accent") if stats.status_level == "over" else _tok(pk, "text")
        self.status_encoder.set_value(f"{stats.percent:.1f}%", color=lvl_color)
        knob_angle = -120.0 + min(1.0, stats.percent / 100.0) * 240.0
        self.status_encoder.nudge_angle(knob_angle)

    # ------------------------------------------------------------------
    # Track Sequencer
    # ------------------------------------------------------------------
    def _update_empty_state(self) -> None:
        if self.tracks:
            self.empty_frame.place_forget()
        else:
            self.empty_frame.place(relx=0.5, rely=0.5, anchor="center")
            self.empty_frame.lift()

    def _on_select_row(self, row: TrackRow) -> None:
        if row in self.rows:
            self._selected_index = self.rows.index(row)
            self._refresh_rows()
            self._set_status(f"SEL · {self._selected_index + 1:02d} {row.track.filename}", "info")

    def _create_row_widget(self, track: Track) -> TrackRow:
        return TrackRow(
            self.scroll_frame,
            track=track,
            palette_key=self.theme_name,
            on_select=self._on_select_row,
            on_play=self._on_play_row,
            on_move_up=self._on_move_up,
            on_move_down=self._on_move_down,
            on_remove=self._on_remove_row,
            on_hover=self._on_hover_path,
            on_drag_start=self._on_drag_start,
            on_drag_motion=self._on_drag_motion,
            on_drag_end=self._on_drag_end,
        )

    def _append_track(self, track: Track) -> None:
        self.tracks.append(track)
        row = self._create_row_widget(track)
        row.pack(fill="x", padx=0, pady=0)
        self.rows.append(row)

    def _repack_rows(self) -> None:
        for row in self.rows:
            row.pack_forget()
        for row in self.rows:
            row.pack(fill="x", padx=0, pady=0)

    def _refresh_rows(self) -> None:
        stats = calculate_capacity(self.tracks, self.mode)
        total = len(self.tracks)
        pad_width = max(2, len(str(total)))
        overflow_start = stats.overflow_first_index
        cur_path = self.player.current_path
        cur_state = self.player.state

        if self._selected_index is not None and not (0 <= self._selected_index < total):
            self._selected_index = None

        for idx, row in enumerate(self.rows):
            is_overflow = overflow_start is not None and idx >= overflow_start
            is_selected = self._selected_index == idx
            is_current = cur_path is not None and os.path.normcase(row.track.path) == os.path.normcase(cur_path)
            row.update_display(
                index=idx,
                total_count=total,
                pad_width=pad_width,
                is_selected=is_selected,
                is_overflow=is_overflow,
                is_playing=is_current and cur_state == "playing",
                is_paused=is_current and cur_state == "paused",
            )

    def _add_file_paths(self, paths: list[str], report_status: bool = True) -> tuple[int, int]:
        added = 0
        skipped = 0
        for raw in paths:
            track = read_track(raw)
            if track is None:
                skipped += 1
                continue
            self._append_track(track)
            added += 1

        self._update_empty_state()
        self._update_capacity_ui()
        self._refresh_rows()
        self.after(20, self._sync_header_gutter)

        if report_status:
            if added and skipped:
                self._set_status(f"{added} música(s) adicionada(s). {skipped} ignorada(s).", "warn")
            elif added:
                self._set_status(f"{added} música(s) adicionada(s).", "ok")
            elif skipped:
                self._set_status(f"Nenhum áudio válido ({skipped} ignorado(s)).", "warn")
        return added, skipped

    def _on_add_files(self) -> None:
        paths = filedialog.askopenfilenames(
            title="Adicionar músicas",
            filetypes=[
                ("Arquivos de áudio", "*.mp3 *.wav *.flac *.wma *.m4a"),
                ("MP3", "*.mp3"),
                ("WAV", "*.wav"),
                ("FLAC", "*.flac"),
                ("M4A", "*.m4a"),
                ("WMA", "*.wma"),
                ("Todos os arquivos", "*.*"),
            ],
        )
        if not paths:
            return
        self._add_file_paths(list(paths))

    def _on_add_folder(self) -> None:
        folder = filedialog.askdirectory(title="Adicionar pasta de músicas")
        if not folder:
            return
        tracks, skipped = scan_paths([folder], recursive=True)
        if not tracks:
            self._set_status("Nenhuma música suportada encontrada nessa pasta.", "warn")
            return
        for track in tracks:
            self._append_track(track)
        self._update_empty_state()
        self._update_capacity_ui()
        self._refresh_rows()
        self.after(20, self._sync_header_gutter)
        msg = f"{len(tracks)} música(s) adicionada(s)."
        if skipped:
            msg += f" ({len(skipped)} ignorada(s))"
            self._set_status(msg, "warn")
        else:
            self._set_status(msg, "ok")

    def _on_clear_list(self) -> None:
        if not self.tracks:
            self._set_status("A lista já está vazia.", "info")
            return

        if not self._clear_armed:
            self._clear_armed = True
            self.clear_btn.set_text("CONFIRMAR")
            self.clear_btn.set_dot(_tok(self.theme_name, "accent"))
            self._set_status("Clique em 'CONFIRMAR' novamente para limpar a lista.", "warn")
            self._clear_confirm_after_id = self.after(3000, self._reset_clear_button)
            return

        if self._clear_confirm_after_id is not None:
            self.after_cancel(self._clear_confirm_after_id)
            self._clear_confirm_after_id = None
        self._reset_clear_button()

        self.player.stop()
        for row in self.rows:
            row.destroy()
        self.rows.clear()
        self.tracks.clear()
        self._selected_index = None
        self._update_empty_state()
        self._update_capacity_ui()
        self._set_status("TRACKLIST LIMPA.", "ok")

    def _reset_clear_button(self) -> None:
        self._clear_armed = False
        self._clear_confirm_after_id = None
        self.clear_btn.set_text("LIMPAR")
        self.clear_btn.set_dot(None)

    def _move_track(self, src_idx: int, dst_idx: int) -> None:
        if src_idx == dst_idx or not (0 <= src_idx < len(self.tracks)) or not (0 <= dst_idx < len(self.tracks)):
            return
        track = self.tracks.pop(src_idx)
        row = self.rows.pop(src_idx)
        self.tracks.insert(dst_idx, track)
        self.rows.insert(dst_idx, row)
        if self._selected_index == src_idx:
            self._selected_index = dst_idx
        elif self._selected_index is not None:
            if src_idx < self._selected_index <= dst_idx:
                self._selected_index -= 1
            elif dst_idx <= self._selected_index < src_idx:
                self._selected_index += 1
        self._repack_rows()
        self._update_capacity_ui()
        self._refresh_rows()
        self._set_status(f"SEQ · {dst_idx + 1:02d} {track.filename}", "info")

    def _on_move_up(self, row: TrackRow) -> None:
        idx = self.rows.index(row)
        if idx > 0:
            self._move_track(idx, idx - 1)

    def _on_move_down(self, row: TrackRow) -> None:
        idx = self.rows.index(row)
        if idx < len(self.rows) - 1:
            self._move_track(idx, idx + 1)

    def _on_remove_row(self, row: TrackRow) -> None:
        idx = self.rows.index(row)
        removed_track = self.tracks.pop(idx)
        self.rows.pop(idx)
        if self._selected_index == idx:
            self._selected_index = None
        elif self._selected_index is not None and idx < self._selected_index:
            self._selected_index -= 1
        if self.player.current_path and os.path.normcase(self.player.current_path) == os.path.normcase(
            removed_track.path
        ):
            self.player.stop()
        row.destroy()
        self._update_empty_state()
        self._update_capacity_ui()
        self._refresh_rows()
        self._set_status(f"REMOVIDA · {removed_track.filename}", "info")

    # ------------------------------------------------------------------
    # Drag-and-Drop Interno
    # ------------------------------------------------------------------
    def _on_drag_start(self, row: TrackRow, _event: object) -> None:
        if len(self.rows) < 2:
            return
        idx = self.rows.index(row)
        self._drag_source_idx = idx
        self._drag_target_idx = idx
        self._selected_index = idx
        row.set_drag_visual(dragging=True)

    def _on_drag_motion(self, _row: TrackRow, event: object) -> None:
        if self._drag_source_idx is None:
            return
        y_root = getattr(event, "y_root", None)
        if y_root is None:
            return

        target_idx = len(self.rows) - 1
        for i, candidate in enumerate(self.rows):
            try:
                mid_y = candidate.winfo_rooty() + (candidate.winfo_height() / 2.0)
            except Exception:
                continue
            if y_root < mid_y:
                target_idx = i
                break

        if target_idx != self._drag_target_idx:
            old_target = self._drag_target_idx
            if old_target is not None and old_target != self._drag_source_idx and 0 <= old_target < len(self.rows):
                self.rows[old_target].set_drag_visual(dragging=False, drop_target=False)
            self._drag_target_idx = target_idx
            if target_idx != self._drag_source_idx and 0 <= target_idx < len(self.rows):
                self.rows[target_idx].set_drag_visual(dragging=False, drop_target=True)

    def _on_drag_end(self, _row: TrackRow, _event: object) -> None:
        src = self._drag_source_idx
        dst = self._drag_target_idx
        self._drag_source_idx = None
        self._drag_target_idx = None

        for r in self.rows:
            r.set_drag_visual(dragging=False, drop_target=False)

        if src is not None and dst is not None and src != dst:
            self._move_track(src, dst)
        else:
            self._refresh_rows()

    # ------------------------------------------------------------------
    # Prévia de Áudio + Loop de Animação
    # ------------------------------------------------------------------
    def _on_play_row(self, row: TrackRow) -> None:
        state, message = self.player.play_or_toggle(row.track.path)
        self._refresh_rows()
        self.oled.set_activity(is_playing=self.player.state == "playing", is_downloading=self._is_downloading)
        level_map = {"playing": "ok", "paused": "warn", "error": "error"}
        self._set_status(message, level_map.get(state, "info"))

    def _animation_tick(self) -> None:
        self._anim_frame = (self._anim_frame + 1) % 8
        if self._anim_frame == 0 and self.player.state == "playing" and not self.player.is_playing():
            self.player.stop()
            self._refresh_rows()
            self.oled.set_activity(is_playing=False, is_downloading=self._is_downloading)
            self._set_status("PRÉVIA FINALIZADA.", "info")

        self.oled.tick()
        self.dl_progress_track.tick()
        for enc in self._encoders:
            enc.tick()

        self._anim_after_id = self.after(32, self._animation_tick)

    # ------------------------------------------------------------------
    # Exportação e Persistência
    # ------------------------------------------------------------------
    def _on_export_folder(self) -> None:
        if not self.tracks:
            self._set_status("Adicione pelo menos uma música antes de exportar.", "warn")
            return
        if self._is_exporting:
            self._set_status("Uma exportação já está em andamento...", "warn")
            return

        dest_dir = filedialog.askdirectory(title="Escolher pasta de destino (pronta para CDBurnerXP)")
        if not dest_dir:
            return

        self.player.stop()
        self._refresh_rows()
        self.oled.set_activity(is_playing=False, is_downloading=self._is_downloading)
        self._is_exporting = True
        self.export_folder_btn.set_enabled(False)
        self.export_folder_btn.set_text("COPIANDO")
        self.open_export_btn.grid_forget()

        tracks_snapshot = list(self.tracks)

        def progress(done: int, total: int, name: str) -> None:
            self.after(0, self._set_status, f"COPY {done}/{total} · {name}", "info", False)

        def worker() -> None:
            try:
                result = export_ready_folder(tracks_snapshot, dest_dir, progress_cb=progress)
                self.after(0, self._on_export_folder_done, result, None)
            except Exception as exc:
                self.after(0, self._on_export_folder_done, None, str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _on_export_folder_done(self, result: object, error: Optional[str]) -> None:
        self._is_exporting = False
        self.export_folder_btn.set_enabled(True)
        self.export_folder_btn.set_text("EXPORTAR")
        if error:
            self._set_status(f"Erro ao exportar pasta: {error}", "error")
            return

        assert result is not None
        copied = getattr(result, "copied_count", 0)
        missing = getattr(result, "missing_paths", [])
        dest_dir = getattr(result, "dest_dir", "")
        self._last_export_dir = dest_dir

        if dest_dir and os.path.isdir(dest_dir):
            self.open_export_btn.grid(row=0, column=2, padx=(SPACE_1, SPACE_2))

        if missing:
            self._set_status(f"EXPORT · {copied} copiada(s), {len(missing)} ausente(s).", "warn")
        else:
            self._set_status(f"READY FOR CDBURNERXP · {copied} faixa(s) em: {dest_dir}", "ok")

    def _on_open_export_dir(self) -> None:
        if self._last_export_dir and os.path.isdir(self._last_export_dir):
            try:
                os.startfile(self._last_export_dir)  # type: ignore[attr-defined]
            except Exception as exc:
                self._set_status(f"Não foi possível abrir a pasta: {exc}", "error")

    def _on_export_m3u(self) -> None:
        if not self.tracks:
            self._set_status("Adicione pelo menos uma música antes de exportar .m3u.", "warn")
            return
        path = filedialog.asksaveasfilename(
            title="Exportar Playlist (.m3u)",
            defaultextension=".m3u",
            filetypes=[("Playlist M3U", "*.m3u")],
            initialfile="playlist_cd.m3u",
        )
        if not path:
            return
        try:
            count = export_m3u(self.tracks, path)
            self._set_status(f"M3U · {count} faixa(s) salvas em: {path}", "ok")
        except Exception as exc:
            self._set_status(f"Erro ao exportar .m3u: {exc}", "error")

    def _on_export_txt(self) -> None:
        if not self.tracks:
            self._set_status("Adicione pelo menos uma música antes de exportar .txt.", "warn")
            return
        path = filedialog.asksaveasfilename(
            title="Exportar Tracklist (.txt)",
            defaultextension=".txt",
            filetypes=[("Texto", "*.txt")],
            initialfile="tracklist_cd.txt",
        )
        if not path:
            return
        try:
            count = export_tracklist_txt(self.tracks, path, self.mode)
            self._set_status(f"TXT · {count} faixa(s) salvas em: {path}", "ok")
        except Exception as exc:
            self._set_status(f"Erro ao exportar .txt: {exc}", "error")

    def _on_save_project(self) -> None:
        path = filedialog.asksaveasfilename(
            title="Salvar Projeto (.json)",
            defaultextension=".json",
            filetypes=[("Projeto MusicSorter", "*.json")],
            initialfile="projeto_cd.json",
        )
        if not path:
            return
        try:
            save_project(self.tracks, self.mode, path)
            self._set_status(f"JSON · PROJETO SALVO: {path}", "ok")
        except Exception as exc:
            self._set_status(f"Erro ao salvar projeto: {exc}", "error")

    def _on_open_project(self) -> None:
        path = filedialog.askopenfilename(
            title="Abrir Projeto (.json)",
            filetypes=[("Projeto MusicSorter", "*.json"), ("Todos os arquivos", "*.*")],
        )
        if not path:
            return
        try:
            mode, tracks, missing = load_project(path)
        except Exception as exc:
            self._set_status(f"Erro ao abrir projeto: {exc}", "error")
            return

        self.player.stop()
        for row in self.rows:
            row.destroy()
        self.rows.clear()
        self.tracks.clear()
        self._selected_index = None

        self.mode = mode
        self.mode_encoder.set_value(MODE_DATA_LABEL if mode == "data" else MODE_AUDIO_LABEL)
        self.mode_encoder.nudge_angle(35.0 if mode == "data" else -35.0)
        for track in tracks:
            self._append_track(track)

        self._update_empty_state()
        self._update_capacity_ui()
        self._refresh_rows()
        self.after(20, self._sync_header_gutter)

        if missing:
            self._set_status(f"JSON · {len(tracks)} carregada(s), {len(missing)} arquivo(s) ausente(s).", "warn")
        else:
            self._set_status(f"JSON · {len(tracks)} faixa(s) carregadas de {os.path.basename(path)}", "ok")

    # ------------------------------------------------------------------
    # Encerramento limpo
    # ------------------------------------------------------------------
    def _on_close(self) -> None:
        if self._anim_after_id is not None:
            try:
                self.after_cancel(self._anim_after_id)
            except Exception:
                pass
            self._anim_after_id = None
        if self._clear_confirm_after_id is not None:
            try:
                self.after_cancel(self._clear_confirm_after_id)
            except Exception:
                pass
            self._clear_confirm_after_id = None
        if self._is_downloading:
            self.downloader.cancel()
        self.player.cleanup()
        self._on_download_pref_change()
        self.destroy()


def main() -> None:
    app = MusicSorterApp()
    app.mainloop()


if __name__ == "__main__":
    main()
