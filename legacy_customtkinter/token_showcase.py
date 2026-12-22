"""MS-80 // Página de Teste dos Design Tokens (OP-1 Field & TP-7).

Execute com:
    .venv\\Scripts\\python.exe token_showcase.py

Mostra:
- Swatches documentados de todos os tokens canônicos (superfície, texto, acento, knobs, LCD)
- Botões físicos táteis (normal, ação principal com ponto laranja, desabilitado, seletor)
- Os 4 encoders OP-1 (marinho, tan, cinza, laranja) com rotação interativa
- Janela LCD/OLED emoldurada com fonte dot-matrix 5×7
- Amostra do Track Sequencer estilo TP-7 (porcelana, hairlines, linha selecionada laranja suave)
"""

from __future__ import annotations

import tkinter as tk
from typing import Optional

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
    HEIGHT_ROW,
    PALETTES,
    RADIUS_MD,
    SPACE_1,
    SPACE_2,
    SPACE_3,
    TRACK_COLS,
    WIDTH_ENCODER,
    spaced,
)
from te_widgets import (
    CompactOLEDDeck,
    EncoderTile,
    TactileCycleKey,
    TactileKey,
)


def _tok(palette_key: str, name: str) -> str:
    return str(PALETTES[palette_key][name])


class TokenShowcaseApp(tk.Tk):
    """Página interativa de validação visual dos design tokens do MusicSorter."""

    def __init__(self, palette_key: str = DEFAULT_PALETTE) -> None:
        super().__init__()
        self.palette_key = palette_key if palette_key in PALETTES else DEFAULT_PALETTE
        self._selected_row = 1
        self._anim_after_id: Optional[str] = None

        self.title("MS-80 // DESIGN TOKENS")
        self.geometry("1040x720")
        self.minsize(920, 640)
        self.configure(bg=_tok(self.palette_key, "bg"))

        self._keys: list[TactileKey] = []
        self._encoders: list[EncoderTile] = []
        self._row_frames: list[tuple[tk.Frame, tk.Frame, list[tk.Label]]] = []

        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._anim_after_id = self.after(32, self._tick)

    def _build_ui(self) -> None:
        pk = self.palette_key
        bg = _tok(pk, "bg")
        panel = _tok(pk, "panel")
        hairline = _tok(pk, "hairline")
        border = _tok(pk, "border")
        text = _tok(pk, "text")
        muted = _tok(pk, "text_muted")
        accent = _tok(pk, "accent")

        root = tk.Frame(self, bg=bg, bd=0)
        root.pack(fill="both", expand=True, padx=SPACE_3, pady=SPACE_2)

        # Cabeçalho
        hdr = tk.Frame(root, bg=bg, bd=0)
        hdr.pack(fill="x", pady=(0, SPACE_2))
        tk.Label(
            hdr,
            text="MS-80 // DESIGN TOKENS",
            bg=bg,
            fg=text,
            font=(FONT_UI, FONT_SIZE_LG, FONT_WEIGHT_BOLD),
        ).pack(side="left")
        tk.Label(
            hdr,
            text=spaced("PORCELAIN · GRAPHITE · TE ORANGE"),
            bg=bg,
            fg=muted,
            font=(FONT_UI, FONT_SIZE_SM, FONT_WEIGHT_NORMAL),
        ).pack(side="right", pady=(SPACE_1 // 2, 0))

        # 1) Swatches
        self._section_label(root, "01 // PALETA CANONICA")
        sw_card = tk.Frame(root, bg=panel, highlightbackground=hairline, highlightthickness=1, bd=0)
        sw_card.pack(fill="x", pady=(0, SPACE_2))

        swatches = (
            ("BASE", "bg"),
            ("PANEL", "panel"),
            ("RECESS", "recess"),
            ("HAIRLINE", "hairline"),
            ("TEXT", "text"),
            ("MUTED", "text_muted"),
            ("ACCENT", "accent"),
            ("SOFT ACC", "accent_soft"),
            ("LCD", "lcd_bg"),
            ("KNOB NVY", "knob_navy"),
            ("KNOB TAN", "knob_tan"),
            ("KNOB GRY", "knob_gray"),
            ("KNOB ORG", "knob_orange"),
        )
        grid = tk.Frame(sw_card, bg=panel, bd=0)
        grid.pack(fill="x", padx=SPACE_2, pady=SPACE_2)
        for i, (label, tok_name) in enumerate(swatches):
            col = i % 7
            row = i // 7
            hex_val = _tok(pk, tok_name)
            cell = tk.Frame(grid, bg=panel, bd=0)
            cell.grid(row=row, column=col, padx=(0, SPACE_2), pady=(0, SPACE_1), sticky="w")
            tk.Frame(
                cell,
                width=40,
                height=24,
                bg=hex_val,
                highlightbackground=border,
                highlightthickness=1,
            ).pack(side="left", padx=(0, SPACE_1))
            info = tk.Frame(cell, bg=panel, bd=0)
            info.pack(side="left")
            tk.Label(
                info,
                text=label,
                bg=panel,
                fg=text,
                font=(FONT_UI, FONT_SIZE_SM, FONT_WEIGHT_BOLD),
                anchor="w",
            ).pack(anchor="w")
            tk.Label(
                info,
                text=hex_val.upper(),
                bg=panel,
                fg=muted,
                font=(FONT_UI, FONT_SIZE_SM, FONT_WEIGHT_NORMAL),
                anchor="w",
            ).pack(anchor="w")

        # 2) Botões + Knobs + LCD
        self._section_label(root, "02 // BOTOES · KNOBS · LCD")
        comp_row = tk.Frame(root, bg=bg, bd=0)
        comp_row.pack(fill="x", pady=(0, SPACE_2))
        comp_row.grid_columnconfigure(1, weight=1)

        # Teclas físicas
        btn_box = tk.Frame(comp_row, bg=bg, bd=0)
        btn_box.grid(row=0, column=0, padx=(0, SPACE_2), sticky="nw")

        k_norm = TactileKey(btn_box, "NORMAL", width=112, height=HEIGHT_KEY, palette_key=pk)
        k_norm.pack(pady=(0, SPACE_1))
        k_prim = TactileKey(
            btn_box,
            "PRIMARY",
            width=112,
            height=HEIGHT_KEY,
            palette_key=pk,
            dot_color=accent,
            command=self._toggle_play_demo,
        )
        k_prim.pack(pady=(0, SPACE_1))
        k_dis = TactileKey(btn_box, "DISABLED", width=112, height=HEIGHT_KEY, palette_key=pk)
        k_dis.set_enabled(False)
        k_dis.pack(pady=(0, SPACE_1))
        k_cyc = TactileCycleKey(
            btn_box,
            values=["mp3", "wav", "flac"],
            initial="mp3",
            width=112,
            height=HEIGHT_KEY,
            palette_key=pk,
        )
        k_cyc.pack()
        self._keys.extend([k_norm, k_prim, k_dis, k_cyc])

        # LCD emoldurado dot-matrix
        self.oled = CompactOLEDDeck(comp_row, height=HEIGHT_DECK, palette_key=pk)
        self.oled.grid(row=0, column=1, padx=(0, SPACE_2), sticky="ew")
        self.oled.update_state(
            mode="audio",
            percent=52.8,
            status_level="ok",
            main_value="42:18",
            limit_label="/ 80:00 MIN",
            secondary_label="68.4 MB",
            track_count=12,
            remaining_text="LIVRE 37:42",
            is_playing=False,
            is_downloading=False,
        )

        # Os 4 knobs OP-1
        enc_box = tk.Frame(comp_row, bg=bg, bd=0)
        enc_box.grid(row=0, column=2, sticky="ne")
        for label, val, cap_key, angle in (
            ("MODE", "AUDIO 80M", "knob_navy", -35.0),
            ("TRACKS", "12 TRK", "knob_tan", 15.0),
            ("LEVEL", "52.8%", "knob_gray", 0.0),
            ("ACTION", "TE ORG", "knob_orange", 35.0),
        ):
            enc = EncoderTile(
                enc_box,
                label=label,
                value=val,
                cap_color_key=cap_key,
                width=WIDTH_ENCODER,
                height=HEIGHT_DECK,
                palette_key=pk,
                initial_angle=angle,
            )
            enc.configure(cursor="hand2")
            enc._command = lambda e=enc: e.rotate_by(30.0)  # noqa: SLF001
            enc.bind("<ButtonPress-1>", enc._on_press)  # noqa: SLF001
            enc.bind("<ButtonRelease-1>", enc._on_release)  # noqa: SLF001
            enc.pack(side="left", padx=(0, SPACE_1 if label != "ACTION" else 0))
            self._encoders.append(enc)

        # 3) Amostra de Lista TP-7
        self._section_label(root, "03 // LINHA DE LISTA (TP-7)")
        list_card = tk.Frame(root, bg=panel, highlightbackground=hairline, highlightthickness=1, bd=0)
        list_card.pack(fill="both", expand=True)

        header = tk.Frame(list_card, bg=panel, height=HEIGHT_HEADER, bd=0)
        header.pack(fill="x", padx=SPACE_1)
        header.pack_propagate(False)
        header.grid_columnconfigure(4, weight=1)
        for col, title, width, anchor in (
            (0, "", TRACK_COLS.marker, "center"),
            (1, "⠿", TRACK_COLS.handle, "center"),
            (2, spaced("NO"), TRACK_COLS.index, "center"),
            (3, spaced("AUD"), TRACK_COLS.play, "center"),
            (4, spaced("TRACK"), 0, "w"),
            (5, spaced("TIME"), TRACK_COLS.time, "e"),
            (6, spaced("SIZE"), TRACK_COLS.size, "e"),
            (7, spaced("SEQ"), TRACK_COLS.seq, "center"),
            (8, spaced("DEL"), TRACK_COLS.delete, "center"),
        ):
            kw = {"width": width} if width else {}
            tk.Label(
                header,
                text=title,
                bg=panel,
                fg=muted,
                font=(FONT_UI, FONT_SIZE_SM, FONT_WEIGHT_NORMAL),
                anchor=anchor,
                **kw,
            ).grid(row=0, column=col, sticky="ew" if col == 4 else "", pady=SPACE_1)
        tk.Frame(list_card, bg=hairline, height=1, bd=0).pack(fill="x", padx=SPACE_1)

        sample_tracks = (
            ("01", "ABERTURA_ANALOGICA.WAV", "03:42", "37.2 MB"),
            ("02", "NOITE_EM_ESTOCOLMO_FINAL.MP3", "04:18", "9.8 MB"),
            ("03", "ENCERRAMENTO_FIELD_MIX.FLAC", "05:06", "28.4 MB"),
        )
        for idx, (num, name, dur, size) in enumerate(sample_tracks):
            row = tk.Frame(list_card, bg=panel, height=HEIGHT_ROW, bd=0)
            row.pack(fill="x", padx=SPACE_1)
            row.pack_propagate(False)
            row.grid_columnconfigure(4, weight=1)

            marker = tk.Frame(row, width=TRACK_COLS.marker, bg=panel, bd=0)
            marker.grid(row=0, column=0, sticky="ns")

            labels: list[tk.Label] = []
            specs = (
                (1, "⠿", TRACK_COLS.handle, "center", muted, FONT_SIZE_MD),
                (2, num, TRACK_COLS.index, "center", muted, FONT_SIZE_MD),
                (3, "▶", TRACK_COLS.play, "center", text, FONT_SIZE_SM),
                (4, name, 0, "w", text, FONT_SIZE_MD),
                (5, dur, TRACK_COLS.time, "e", text, FONT_SIZE_MD),
                (6, size, TRACK_COLS.size, "e", muted, FONT_SIZE_MD),
                (7, "▲ ▼", TRACK_COLS.seq, "center", muted, FONT_SIZE_SM),
                (8, "×", TRACK_COLS.delete, "center", muted, FONT_SIZE_MD),
            )
            for col, val, width, anchor, fg, fsize in specs:
                kw = {"width": width} if width else {}
                lbl = tk.Label(
                    row,
                    text=val,
                    bg=panel,
                    fg=fg,
                    font=(FONT_UI, fsize, FONT_WEIGHT_NORMAL),
                    anchor=anchor,
                    **kw,
                )
                lbl.grid(row=0, column=col, sticky="ew" if col == 4 else "", pady=SPACE_1)
                lbl.bind("<Button-1>", lambda _e, i=idx: self._select_row(i))
                labels.append(lbl)
            row.bind("<Button-1>", lambda _e, i=idx: self._select_row(i))
            self._row_frames.append((row, marker, labels))
            if idx < len(sample_tracks) - 1:
                tk.Frame(list_card, bg=hairline, height=1, bd=0).pack(fill="x", padx=SPACE_1)

        self._apply_selection()

    def _section_label(self, parent: tk.Misc, text: str) -> None:
        tk.Label(
            parent,
            text=spaced(text),
            bg=_tok(self.palette_key, "bg"),
            fg=_tok(self.palette_key, "text_muted"),
            font=(FONT_UI, FONT_SIZE_SM, FONT_WEIGHT_NORMAL),
            anchor="w",
        ).pack(fill="x", pady=(0, SPACE_1))

    def _select_row(self, idx: int) -> None:
        self._selected_row = idx
        self._apply_selection()

    def _apply_selection(self) -> None:
        panel = _tok(self.palette_key, "panel")
        soft = _tok(self.palette_key, "accent_soft")
        accent = _tok(self.palette_key, "accent")
        for idx, (row, marker, labels) in enumerate(self._row_frames):
            is_sel = idx == self._selected_row
            bg = soft if is_sel else panel
            row.configure(bg=bg)
            marker.configure(bg=accent if is_sel else bg)
            for lbl in labels:
                lbl.configure(bg=bg)

    def _toggle_play_demo(self) -> None:
        self.oled.set_activity(is_playing=not self.oled.is_playing, is_downloading=False)

    def _tick(self) -> None:
        self.oled.tick()
        for enc in self._encoders:
            enc.tick()
        self._anim_after_id = self.after(32, self._tick)

    def _on_close(self) -> None:
        if self._anim_after_id is not None:
            try:
                self.after_cancel(self._anim_after_id)
            except Exception:
                pass
            self._anim_after_id = None
        self.destroy()


def main() -> None:
    app = TokenShowcaseApp()
    app.mainloop()


if __name__ == "__main__":
    main()
