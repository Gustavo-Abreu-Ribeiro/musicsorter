"""Widgets táteis TE (OP-1 Field & TP-7) construídos exclusivamente com design_tokens.py."""

from __future__ import annotations

import math
import tkinter as tk
from typing import Callable, Optional

from PIL import Image, ImageDraw, ImageFilter, ImageTk

from design_tokens import (
    DEFAULT_PALETTE,
    FONT_SIZE_MD,
    FONT_SIZE_SM,
    FONT_UI,
    FONT_WEIGHT_BOLD,
    FONT_WEIGHT_NORMAL,
    HEIGHT_DECK,
    HEIGHT_KEY,
    KEY_PRESS_SINK_PX,
    PALETTES,
    RADIUS_MD,
    RADIUS_SM,
    SHADOW_BLUR_PX,
    SHADOW_OFFSET_Y_PX,
    WIDTH_ENCODER,
    WIDTH_SPEAKER,
    spaced,
)

_photo_cache: dict[tuple[object, ...], ImageTk.PhotoImage] = {}
_CACHE_LIMIT = 400

# ---------------------------------------------------------------------------
# Bitmap 5×7 dot-matrix exclusivo para displays LCD/OLED emoldurados
# ---------------------------------------------------------------------------
_DOT_GLYPHS_5X7: dict[str, tuple[str, ...]] = {
    "0": (".###.", "#...#", "#..##", "#.#.#", "##..#", "#...#", ".###."),
    "1": ("..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."),
    "2": (".###.", "#...#", "....#", "..##.", ".#...", "#....", "#####"),
    "3": ("####.", "....#", "....#", ".###.", "....#", "....#", "####."),
    "4": ("...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."),
    "5": ("#####", "#....", "####.", "....#", "....#", "#...#", ".###."),
    "6": (".###.", "#....", "####.", "#...#", "#...#", "#...#", ".###."),
    "7": ("#####", "....#", "...#.", "..#..", ".#...", ".#...", ".#..."),
    "8": (".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."),
    "9": (".###.", "#...#", "#...#", ".####", "....#", "....#", ".###."),
    "A": (".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "B": ("####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."),
    "C": (".####", "#....", "#....", "#....", "#....", "#....", ".####"),
    "D": ("####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."),
    "E": ("#####", "#....", "#....", "####.", "#....", "#....", "#####"),
    "F": ("#####", "#....", "#....", "####.", "#....", "#....", "#...."),
    "G": (".####", "#....", "#....", "#..##", "#...#", "#...#", ".###."),
    "H": ("#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "I": (".###.", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."),
    "J": ("..###", "...#.", "...#.", "...#.", "#..#.", "#..#.", ".##.."),
    "K": ("#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"),
    "L": ("#....", "#....", "#....", "#....", "#....", "#....", "#####"),
    "M": ("#...#", "##.##", "#.#.#", "#...#", "#...#", "#...#", "#...#"),
    "N": ("#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"),
    "O": (".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "P": ("####.", "#...#", "#...#", "####.", "#....", "#....", "#...."),
    "Q": (".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"),
    "R": ("####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"),
    "S": (".####", "#....", "#....", ".###.", "....#", "....#", "####."),
    "T": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."),
    "U": ("#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "V": ("#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."),
    "W": ("#...#", "#...#", "#...#", "#...#", "#.#.#", "##.##", "#...#"),
    "X": ("#...#", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "#...#"),
    "Y": ("#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."),
    "Z": ("#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"),
    ":": (".....", "..#..", "..#..", ".....", "..#..", "..#..", "....."),
    ".": (".....", ".....", ".....", ".....", ".....", "..#..", "..#.."),
    "/": ("....#", "...#.", "...#.", "..#..", ".#...", ".#...", "#...."),
    "%": ("##..#", "##.#.", "...#.", "..#..", ".#...", ".#.##", "#..##"),
    "-": (".....", ".....", ".....", ".###.", ".....", ".....", "....."),
    "+": (".....", "..#..", "..#..", "#####", "..#..", "..#..", "....."),
    "!": ("..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."),
    " ": (".....", ".....", ".....", ".....", ".....", ".....", "....."),
}


def draw_dot_matrix_text(
    canvas: tk.Canvas,
    x: float,
    y: float,
    text: str,
    *,
    color: str,
    dot_step: float = 3.0,
    dot_radius: float = 1.05,
    dim_color: Optional[str] = None,
    anchor: str = "nw",
) -> float:
    """Desenha texto em grade circular dot-matrix 5×7 (exclusivo para displays LCD)."""
    upper = text.upper()
    char_w = 5 * dot_step
    gap = dot_step * 1.4
    total_w = len(upper) * char_w + max(0, len(upper) - 1) * gap
    total_h = 7 * dot_step

    start_x = x
    start_y = y
    if "e" in anchor:
        start_x = x - total_w
    elif anchor in ("n", "s", "center"):
        start_x = x - total_w / 2.0
    if "s" in anchor:
        start_y = y - total_h
    elif anchor in ("w", "e", "center"):
        start_y = y - total_h / 2.0

    cursor_x = start_x
    for ch in upper:
        glyph = _DOT_GLYPHS_5X7.get(ch, _DOT_GLYPHS_5X7[" "])
        for row_idx, row_bits in enumerate(glyph):
            cy = start_y + row_idx * dot_step + dot_step / 2.0
            for col_idx, bit in enumerate(row_bits):
                cx = cursor_x + col_idx * dot_step + dot_step / 2.0
                if bit == "#":
                    canvas.create_oval(
                        cx - dot_radius,
                        cy - dot_radius,
                        cx + dot_radius,
                        cy + dot_radius,
                        fill=color,
                        outline="",
                    )
                elif dim_color:
                    canvas.create_oval(
                        cx - dot_radius * 0.75,
                        cy - dot_radius * 0.75,
                        cx + dot_radius * 0.75,
                        cy + dot_radius * 0.75,
                        fill=dim_color,
                        outline="",
                    )
        cursor_x += char_w + gap
    return total_w


def _token_str(palette_key: str, name: str) -> str:
    return str(PALETTES[palette_key][name])


def _token_rgba(palette_key: str, name: str) -> tuple[int, int, int, int]:
    val = PALETTES[palette_key][name]
    assert isinstance(val, tuple)
    return int(val[0]), int(val[1]), int(val[2]), int(val[3])


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _get_cached_photo(key: tuple[object, ...]) -> Optional[ImageTk.PhotoImage]:
    root = tk._default_root  # type: ignore[attr-defined]
    if root is None:
        return None
    full_key = (id(root), *key)
    photo = _photo_cache.get(full_key)
    if photo is not None and getattr(photo, "_PhotoImage__photo", None) is not None:
        # Verifica se o photo pertence ao mesmo interpretador Tcl vivo
        if getattr(photo, "_tk_root_id", None) == id(root):
            return photo
    return None


def _cache_put(key: tuple[object, ...], photo: ImageTk.PhotoImage) -> ImageTk.PhotoImage:
    root = tk._default_root  # type: ignore[attr-defined]
    root_id = id(root) if root is not None else 0
    # Limpa entradas antigas de outro Tk root destruído
    stale = [k for k in _photo_cache if k[0] != root_id]
    for old_key in stale:
        _photo_cache.pop(old_key, None)
    if len(_photo_cache) >= _CACHE_LIMIT:
        for old_key in list(_photo_cache.keys())[:80]:
            _photo_cache.pop(old_key, None)
    setattr(photo, "_tk_root_id", root_id)
    _photo_cache[(root_id, *key)] = photo
    return photo


def clear_photo_cache() -> None:
    """Limpa cache de imagens Tkinter (útil ao encerrar janela raiz)."""
    _photo_cache.clear()


def render_keycap_photo(
    w: int,
    h: int,
    palette_key: str,
    state: str = "normal",
    radius: int = RADIUS_SM,
    surface_key: str = "bg",
) -> ImageTk.PhotoImage:
    """Tecla física porcelana 2× supersampled: bisel sutil + sombra curta e suave."""
    key = ("key", w, h, palette_key, state, radius, surface_key)
    cached = _get_cached_photo(key)
    if cached is not None:
        return cached

    scale = 2
    sw, sh = w * scale, h * scale
    bg_rgb = _hex_to_rgb(_token_str(palette_key, surface_key))
    img = Image.new("RGBA", (sw, sh), (*bg_rgb, 255))

    pad = 1 * scale
    r = radius * scale
    sink = KEY_PRESS_SINK_PX * scale if state == "pressed" else 0

    if state == "pressed":
        fill_hex = _token_str(palette_key, "recess")
        edge_hex = _token_str(palette_key, "border")
        cast_shadow = False
    elif state == "hover":
        fill_hex = _token_str(palette_key, "panel_hover")
        edge_hex = _token_str(palette_key, "border")
        cast_shadow = True
    elif state == "disabled":
        fill_hex = _token_str(palette_key, "bg")
        edge_hex = _token_str(palette_key, "hairline")
        cast_shadow = False
    else:
        fill_hex = _token_str(palette_key, "panel")
        edge_hex = _token_str(palette_key, "border")
        cast_shadow = True

    kx0 = pad
    ky0 = pad + sink
    kx1 = sw - pad - 1
    ky1 = sh - 3 * scale + min(sink, 2 * scale)

    # Sombra curta e suave (sem borrão exagerado)
    if cast_shadow:
        sr, sg, sb, sa = _token_rgba(palette_key, "shadow_rgba")
        shadow_layer = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        sd = ImageDraw.Draw(shadow_layer)
        sy = int(SHADOW_OFFSET_Y_PX * scale)
        sd.rounded_rectangle([kx0, ky0 + sy, kx1, ky1 + sy], radius=r, fill=(sr, sg, sb, sa))
        shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=SHADOW_BLUR_PX * scale))
        img = Image.alpha_composite(img, shadow_layer)

    d = ImageDraw.Draw(img)
    d.rounded_rectangle(
        [kx0, ky0, kx1, ky1],
        radius=r,
        fill=(*_hex_to_rgb(fill_hex), 255),
        outline=(*_hex_to_rgb(edge_hex), 255),
        width=max(1, scale // 2),
    )

    if state == "pressed":
        ir, ig, ib, ia = _token_rgba(palette_key, "inner_shadow_rgba")
        d.line([(kx0 + r, ky0 + scale), (kx1 - r, ky0 + scale)], fill=(ir, ig, ib, ia), width=scale)
    elif state != "disabled":
        bevel_rgb = _hex_to_rgb(_token_str(palette_key, "bevel_light"))
        d.line([(kx0 + r, ky0 + scale), (kx1 - r, ky0 + scale)], fill=(*bevel_rgb, 210), width=scale)

    final = img.resize((w, h), Image.Resampling.LANCZOS)
    return _cache_put(key, ImageTk.PhotoImage(final))


def render_speaker_tile_photo(w: int, h: int, palette_key: str) -> ImageTk.PhotoImage:
    """Tile quadrado porcelana com grade perfurada 8×8 e bisel sutil."""
    key = ("speaker", w, h, palette_key)
    cached = _get_cached_photo(key)
    if cached is not None:
        return cached

    scale = 2
    sw, sh = w * scale, h * scale
    bg_rgb = _hex_to_rgb(_token_str(palette_key, "bg"))
    img = Image.new("RGBA", (sw, sh), (*bg_rgb, 255))

    pad = 1 * scale
    r = RADIUS_MD * scale
    sy = int(SHADOW_OFFSET_Y_PX * scale)

    sr, sg, sb, sa = _token_rgba(palette_key, "shadow_rgba")
    shadow_layer = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    ImageDraw.Draw(shadow_layer).rounded_rectangle(
        [pad, pad + sy, sw - pad - 1, sh - 3 * scale + sy],
        radius=r,
        fill=(sr, sg, sb, sa),
    )
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=SHADOW_BLUR_PX * scale))
    img = Image.alpha_composite(img, shadow_layer)

    d = ImageDraw.Draw(img)
    tx0, ty0, tx1, ty1 = pad, pad, sw - pad - 1, sh - 3 * scale
    d.rounded_rectangle(
        [tx0, ty0, tx1, ty1],
        radius=r,
        fill=(*_hex_to_rgb(_token_str(palette_key, "panel")), 255),
        outline=(*_hex_to_rgb(_token_str(palette_key, "border")), 255),
        width=max(1, scale // 2),
    )
    d.line(
        [(tx0 + r, ty0 + scale), (tx1 - r, ty0 + scale)],
        fill=(*_hex_to_rgb(_token_str(palette_key, "bevel_light")), 210),
        width=scale,
    )

    cols, rows = 8, 8
    gx_pad = 13 * scale
    gy_pad = 13 * scale
    step_x = (tx1 - tx0 - gx_pad * 2) / max(1, cols - 1)
    step_y = (ty1 - ty0 - gy_pad * 2) / max(1, rows - 1)
    hole_r = 1.85 * scale
    dark_rgb = _hex_to_rgb(_token_str(palette_key, "hole_dark"))
    rim_rgb = _hex_to_rgb(_token_str(palette_key, "hole_rim"))

    for row in range(rows):
        for col in range(cols):
            if (row in (0, rows - 1)) and (col in (0, cols - 1)):
                continue
            cx = tx0 + gx_pad + col * step_x
            cy = ty0 + gy_pad + row * step_y
            d.ellipse(
                [cx - hole_r, cy - hole_r + 0.6 * scale, cx + hole_r, cy + hole_r + 0.6 * scale],
                fill=(*rim_rgb, 190),
            )
            d.ellipse([cx - hole_r, cy - hole_r, cx + hole_r, cy + hole_r], fill=(*dark_rgb, 255))

    final = img.resize((w, h), Image.Resampling.LANCZOS)
    return _cache_put(key, ImageTk.PhotoImage(final))


def render_encoder_tile_photo(
    w: int,
    h: int,
    palette_key: str,
    cap_color: str,
    angle_deg: float,
    pressed: bool = False,
) -> ImageTk.PhotoImage:
    """Tile OP-1 Field plano em porcelana com knob cilíndrico sutil e tampa colorida."""
    q_angle = round(angle_deg / 5.0) * 5.0
    key = ("enc", w, h, palette_key, cap_color, q_angle, pressed)
    cached = _get_cached_photo(key)
    if cached is not None:
        return cached

    scale = 2
    sw, sh = w * scale, h * scale
    bg_rgb = _hex_to_rgb(_token_str(palette_key, "bg"))
    img = Image.new("RGBA", (sw, sh), (*bg_rgb, 255))

    pad = 1 * scale
    r = RADIUS_MD * scale
    sy = int(SHADOW_OFFSET_Y_PX * scale)

    sr, sg, sb, sa = _token_rgba(palette_key, "shadow_rgba")
    shadow_layer = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    ImageDraw.Draw(shadow_layer).rounded_rectangle(
        [pad, pad + sy, sw - pad - 1, sh - 3 * scale + sy],
        radius=r,
        fill=(sr, sg, sb, sa),
    )
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=SHADOW_BLUR_PX * scale))
    img = Image.alpha_composite(img, shadow_layer)

    d = ImageDraw.Draw(img)
    tx0, ty0, tx1, ty1 = pad, pad, sw - pad - 1, sh - 3 * scale
    d.rounded_rectangle(
        [tx0, ty0, tx1, ty1],
        radius=r,
        fill=(*_hex_to_rgb(_token_str(palette_key, "panel")), 255),
        outline=(*_hex_to_rgb(_token_str(palette_key, "border")), 255),
        width=max(1, scale // 2),
    )
    d.line(
        [(tx0 + r, ty0 + scale), (tx1 - r, ty0 + scale)],
        fill=(*_hex_to_rgb(_token_str(palette_key, "bevel_light")), 210),
        width=scale,
    )

    cx = sw / 2.0
    cy = sh / 2.0 - 1 * scale + (scale if pressed else 0)
    well_r = 24 * scale
    d.ellipse(
        [cx - well_r, cy - well_r, cx + well_r, cy + well_r],
        fill=(*_hex_to_rgb(_token_str(palette_key, "recess")), 255),
        outline=(*_hex_to_rgb(_token_str(palette_key, "hairline")), 255),
        width=scale,
    )

    knob_r = 18 * scale
    if not pressed:
        ks = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        ImageDraw.Draw(ks).ellipse(
            [cx - knob_r + scale, cy - knob_r + 2 * scale, cx + knob_r + scale, cy + knob_r + 2 * scale],
            fill=(sr, sg, sb, min(255, int(sa * 1.25))),
        )
        ks = ks.filter(ImageFilter.GaussianBlur(radius=1.6 * scale))
        img = Image.alpha_composite(img, ks)

    d = ImageDraw.Draw(img)
    d.ellipse(
        [cx - knob_r, cy - knob_r, cx + knob_r, cy + knob_r],
        fill=(*_hex_to_rgb(_token_str(palette_key, "panel_hover")), 255),
        outline=(*_hex_to_rgb(_token_str(palette_key, "border")), 255),
        width=scale,
    )
    d.arc(
        [cx - knob_r + scale, cy - knob_r + scale, cx + knob_r - scale, cy + knob_r - scale],
        start=205,
        end=335,
        fill=(*_hex_to_rgb(_token_str(palette_key, "bevel_light")), 210),
        width=scale,
    )

    cap_r = 11 * scale
    d.ellipse([cx - cap_r, cy - cap_r, cx + cap_r, cy + cap_r], fill=(*_hex_to_rgb(cap_color), 255))

    rad = math.radians(q_angle - 90.0)
    nx0 = cx + math.cos(rad) * (3.5 * scale)
    ny0 = cy + math.sin(rad) * (3.5 * scale)
    nx1 = cx + math.cos(rad) * (cap_r - 2.0 * scale)
    ny1 = cy + math.sin(rad) * (cap_r - 2.0 * scale)
    d.line([(nx0, ny0), (nx1, ny1)], fill=(239, 236, 230, 240), width=int(1.8 * scale))

    final = img.resize((w, h), Image.Resampling.LANCZOS)
    return _cache_put(key, ImageTk.PhotoImage(final))


class TactileKey(tk.Canvas):
    """Tecla física porcelana com relevo suave e estado pressed afundado."""

    def __init__(
        self,
        master: tk.Misc,
        text: str,
        width: int = 96,
        height: int = HEIGHT_KEY,
        palette_key: str = DEFAULT_PALETTE,
        command: Optional[Callable[[], None]] = None,
        dot_color: Optional[str] = None,
        radius: int = RADIUS_SM,
        surface_key: str = "bg",
        wide_tracking: bool = True,
    ) -> None:
        super().__init__(
            master,
            width=width,
            height=height,
            bg=_token_str(palette_key, surface_key),
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self._width = width
        self._height = height
        self._text = text
        self._palette_key = palette_key
        self._surface_key = surface_key
        self._command = command
        self._dot_color = dot_color
        self._radius = radius
        self._wide_tracking = wide_tracking
        self._state = "normal"  # "normal" | "hover" | "pressed" | "disabled"
        self._is_down = False
        self._photo: Optional[ImageTk.PhotoImage] = None

        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self._render()

    def _on_enter(self, _event: object) -> None:
        if self._state == "disabled":
            return
        self._state = "pressed" if self._is_down else "hover"
        self._render()

    def _on_leave(self, _event: object) -> None:
        if self._state == "disabled":
            return
        self._state = "normal"
        self._render()

    def _on_press(self, _event: object) -> None:
        if self._state == "disabled":
            return
        self._is_down = True
        self._state = "pressed"
        self._render()

    def _on_release(self, event: tk.Event) -> None:
        if self._state == "disabled":
            self._is_down = False
            return
        was_down = self._is_down
        self._is_down = False
        inside = 0 <= event.x <= self._width and 0 <= event.y <= self._height
        self._state = "hover" if inside else "normal"
        self._render()
        if was_down and inside and self._command is not None:
            self._command()

    def set_text(self, text: str) -> None:
        if text != self._text:
            self._text = text
            self._render()

    def set_dot(self, dot_color: Optional[str]) -> None:
        if dot_color != self._dot_color:
            self._dot_color = dot_color
            self._render()

    def set_enabled(self, enabled: bool) -> None:
        new_state = "normal" if enabled else "disabled"
        if new_state != self._state:
            self._state = new_state
            self._is_down = False
            self.configure(cursor="hand2" if enabled else "arrow")
            self._render()

    def apply_palette(self, palette_key: str) -> None:
        self._palette_key = palette_key
        self.configure(bg=_token_str(palette_key, self._surface_key))
        self._render()

    def _render(self) -> None:
        self.delete("all")
        self._photo = render_keycap_photo(
            self._width,
            self._height,
            self._palette_key,
            self._state,
            radius=self._radius,
            surface_key=self._surface_key,
        )
        self.create_image(0, 0, anchor="nw", image=self._photo)

        shift_y = KEY_PRESS_SINK_PX if self._state == "pressed" else 0
        cy = self._height / 2.0 - 1.0 + shift_y
        text_color = _token_str(self._palette_key, "text_muted" if self._state == "disabled" else "text")
        display_text = spaced(self._text) if self._wide_tracking else self._text.upper()

        if self._dot_color:
            dot_r = 3.0
            dot_col = _token_str(self._palette_key, "text_muted") if self._state == "disabled" else self._dot_color
            tid = self.create_text(
                0,
                0,
                text=display_text,
                fill=text_color,
                font=(FONT_UI, FONT_SIZE_SM, FONT_WEIGHT_BOLD),
                anchor="w",
            )
            bbox = self.bbox(tid)
            text_w = (bbox[2] - bbox[0]) if bbox else len(display_text) * 6.0
            gap = 7.0
            total_w = dot_r * 2 + gap + text_w
            start_x = (self._width - total_w) / 2.0
            self.create_oval(
                start_x,
                cy - dot_r,
                start_x + dot_r * 2,
                cy + dot_r,
                fill=dot_col,
                outline="",
            )
            self.coords(tid, start_x + dot_r * 2 + gap, cy + 0.5)
        else:
            self.create_text(
                self._width / 2.0,
                cy + 0.5,
                text=display_text,
                fill=text_color,
                font=(FONT_UI, FONT_SIZE_SM, FONT_WEIGHT_BOLD),
                anchor="center",
            )


class TactileCycleKey(TactileKey):
    """Tecla seletora física: clique esquerdo avança, clique direito volta."""

    def __init__(
        self,
        master: tk.Misc,
        values: list[str],
        initial: str,
        width: int = 72,
        height: int = HEIGHT_KEY,
        palette_key: str = DEFAULT_PALETTE,
        display_map: Optional[dict[str, str]] = None,
        on_change: Optional[Callable[[str], None]] = None,
    ) -> None:
        self._values = list(values)
        self._index = self._values.index(initial) if initial in self._values else 0
        self._display_map = display_map or {}
        self._on_change = on_change
        super().__init__(
            master,
            text=self._format_label(self._values[self._index]),
            width=width,
            height=height,
            palette_key=palette_key,
            command=self._next,
            wide_tracking=False,
        )
        self.bind("<Button-3>", self._prev)

    def _format_label(self, val: str) -> str:
        return self._display_map.get(val, val.upper())

    def get(self) -> str:
        return self._values[self._index]

    def set(self, val: str) -> None:
        if val in self._values:
            self._index = self._values.index(val)
            self.set_text(self._format_label(val))

    def _next(self) -> None:
        self._index = (self._index + 1) % len(self._values)
        val = self._values[self._index]
        self.set_text(self._format_label(val))
        if self._on_change:
            self._on_change(val)

    def _prev(self, _event: object) -> None:
        self._index = (self._index - 1) % len(self._values)
        val = self._values[self._index]
        self.set_text(self._format_label(val))
        if self._on_change:
            self._on_change(val)


class SculptedSpeakerTile(tk.Canvas):
    """Tile perfurado quadrado OP-1 Field."""

    def __init__(
        self,
        master: tk.Misc,
        width: int = WIDTH_SPEAKER,
        height: int = HEIGHT_DECK,
        palette_key: str = DEFAULT_PALETTE,
    ) -> None:
        super().__init__(
            master,
            width=width,
            height=height,
            bg=_token_str(palette_key, "bg"),
            highlightthickness=0,
            bd=0,
        )
        self._width = width
        self._height = height
        self._palette_key = palette_key
        self._photo: Optional[ImageTk.PhotoImage] = None
        self._render()

    def apply_palette(self, palette_key: str) -> None:
        self._palette_key = palette_key
        self.configure(bg=_token_str(palette_key, "bg"))
        self._render()

    def _render(self) -> None:
        self.delete("all")
        self._photo = render_speaker_tile_photo(self._width, self._height, self._palette_key)
        self.create_image(0, 0, anchor="nw", image=self._photo)


class EncoderTile(tk.Canvas):
    """Encoder OP-1 Field (marinho, tan, cinza ou laranja) com rotação interpolada."""

    def __init__(
        self,
        master: tk.Misc,
        label: str,
        value: str,
        cap_color_key: str,
        width: int = WIDTH_ENCODER,
        height: int = HEIGHT_DECK,
        palette_key: str = DEFAULT_PALETTE,
        command: Optional[Callable[[], None]] = None,
        initial_angle: float = 0.0,
    ) -> None:
        super().__init__(
            master,
            width=width,
            height=height,
            bg=_token_str(palette_key, "bg"),
            highlightthickness=0,
            bd=0,
            cursor="hand2" if command else "arrow",
        )
        self._width = width
        self._height = height
        self._label = label
        self._value = value
        self._cap_color_key = cap_color_key
        self._palette_key = palette_key
        self._command = command
        self._angle = initial_angle
        self._target_angle = initial_angle
        self._pressed = False
        self._photo: Optional[ImageTk.PhotoImage] = None
        self._value_color: Optional[str] = None

        if command:
            self.bind("<ButtonPress-1>", self._on_press)
            self.bind("<ButtonRelease-1>", self._on_release)

        self._render()

    def _on_press(self, _event: object) -> None:
        self._pressed = True
        self._render()

    def _on_release(self, event: tk.Event) -> None:
        was = self._pressed
        self._pressed = False
        inside = 0 <= event.x <= self._width and 0 <= event.y <= self._height
        self._render()
        if was and inside and self._command is not None:
            self._command()

    def set_value(self, value: str, color: Optional[str] = None) -> None:
        if value != self._value or color != self._value_color:
            self._value = value
            self._value_color = color
            self._render()

    def nudge_angle(self, target_angle: float) -> None:
        self._target_angle = target_angle

    def rotate_by(self, delta_deg: float) -> None:
        self._target_angle += delta_deg

    def tick(self) -> bool:
        diff = self._target_angle - self._angle
        if abs(diff) < 0.8:
            if self._angle != self._target_angle:
                self._angle = self._target_angle
                self._render()
            return False
        self._angle += diff * 0.28
        self._render()
        return True

    def apply_palette(self, palette_key: str) -> None:
        self._palette_key = palette_key
        self.configure(bg=_token_str(palette_key, "bg"))
        self._render()

    def _render(self) -> None:
        cap_color = _token_str(self._palette_key, self._cap_color_key)
        self.delete("all")
        self._photo = render_encoder_tile_photo(
            self._width,
            self._height,
            self._palette_key,
            cap_color,
            self._angle,
            pressed=self._pressed,
        )
        self.create_image(0, 0, anchor="nw", image=self._photo)

        self.create_text(
            self._width / 2.0,
            11,
            text=spaced(self._label),
            fill=_token_str(self._palette_key, "text_muted"),
            font=(FONT_UI, FONT_SIZE_SM, FONT_WEIGHT_NORMAL),
            anchor="center",
        )
        self.create_text(
            self._width / 2.0,
            self._height - 13,
            text=self._value.upper(),
            fill=self._value_color or _token_str(self._palette_key, "text"),
            font=(FONT_UI, FONT_SIZE_SM, FONT_WEIGHT_BOLD),
            anchor="center",
        )


class CompactOLEDDeck(tk.Canvas):
    """Pequena janela LCD/OLED preta emoldurada com fonte dot-matrix off-white."""

    def __init__(
        self,
        master: tk.Misc,
        height: int = HEIGHT_DECK,
        palette_key: str = DEFAULT_PALETTE,
    ) -> None:
        super().__init__(
            master,
            height=height,
            bg=_token_str(palette_key, "bg"),
            highlightthickness=0,
            bd=0,
        )
        self._palette_key = palette_key
        self._height = height
        self.mode = "audio"
        self.target_percent = 0.0
        self.display_percent = 0.0
        self.status_level = "ok"
        self.main_value = "00:00"
        self.limit_label = "/ 80:00 MIN"
        self.secondary_label = "0.0 MB"
        self.track_count = 0
        self.usage_text = "00:00 / 80:00 MIN"
        self.remaining_text = "LIVRE 80:00"
        self.is_playing = False
        self.is_downloading = False
        self._disc_angle = 0.0
        self._spin_vel = 0.0
        self._pulse_phase = 0.0
        self.bind("<Configure>", lambda _e: self._redraw())

    def apply_palette(self, palette_key: str) -> None:
        self._palette_key = palette_key
        self.configure(bg=_token_str(palette_key, "bg"))
        self._redraw()

    def update_state(
        self,
        *,
        mode: str,
        percent: float,
        status_level: str,
        main_value: str,
        limit_label: str,
        secondary_label: str,
        track_count: int,
        remaining_text: str,
        is_playing: bool,
        is_downloading: bool,
    ) -> None:
        self.mode = mode
        self.target_percent = max(0.0, percent)
        self.status_level = status_level
        self.main_value = main_value
        self.limit_label = limit_label
        self.secondary_label = secondary_label
        self.track_count = track_count
        self.usage_text = f"{main_value} {limit_label}"
        self.remaining_text = remaining_text
        self.is_playing = is_playing
        self.is_downloading = is_downloading
        self._redraw()

    def set_activity(self, *, is_playing: bool, is_downloading: bool) -> None:
        if is_playing != self.is_playing or is_downloading != self.is_downloading:
            self.is_playing = is_playing
            self.is_downloading = is_downloading
            self._redraw()

    def tick(self) -> None:
        dirty = False
        diff = self.target_percent - self.display_percent
        if abs(diff) > 0.08:
            self.display_percent += diff * 0.22
            dirty = True
        elif self.display_percent != self.target_percent:
            self.display_percent = self.target_percent
            dirty = True

        target_vel = 6.5 if self.is_playing else (4.2 if self.is_downloading else 0.0)
        v_diff = target_vel - self._spin_vel
        if abs(v_diff) > 0.06:
            self._spin_vel += v_diff * 0.14
        else:
            self._spin_vel = target_vel

        if self._spin_vel > 0.08:
            self._disc_angle = (self._disc_angle + self._spin_vel) % 360.0
            dirty = True

        if self.is_downloading or self.status_level == "over":
            self._pulse_phase = (self._pulse_phase + 0.24) % (2.0 * math.pi)
            dirty = True

        if dirty:
            self._redraw()

    def _status_color(self) -> str:
        if self.status_level == "over":
            return _token_str(self._palette_key, "lcd_over")
        if self.status_level == "warn":
            return _token_str(self._palette_key, "lcd_warn")
        return _token_str(self._palette_key, "lcd_ok")

    def _redraw(self) -> None:
        self.delete("all")
        pk = self._palette_key
        lcd_bg = _token_str(pk, "lcd_bg")
        lcd_bezel = _token_str(pk, "lcd_bezel")
        lcd_inner_rim = _token_str(pk, "lcd_inner_rim")
        lcd_text = _token_str(pk, "lcd_text")
        lcd_muted = _token_str(pk, "lcd_muted")
        lcd_track = _token_str(pk, "lcd_track")
        accent = _token_str(pk, "accent")
        bevel_light = _token_str(pk, "bevel_light")
        status_col = self._status_color()

        w = max(self.winfo_width(), 340)
        h = max(self.winfo_height(), self._height)

        # Moldura externa de alumínio com bisel fino
        pad = 1
        self.create_rectangle(pad, pad, w - pad - 1, h - 3, fill=lcd_bezel, outline=lcd_bezel, width=1)
        self.create_line(pad + 1, h - 2, w - pad - 1, h - 2, fill=bevel_light, width=1)

        ox0, oy0, ox1, oy1 = pad + 4, pad + 4, w - pad - 5, h - 7
        self.create_rectangle(ox0, oy0, ox1, oy1, fill=lcd_bg, outline=lcd_inner_rim, width=1)

        cy = (oy0 + oy1) / 2.0

        # Mini disco vetorial giratório estilo OP-1 Field / TP-7
        cx = ox0 + 40
        r_outer = 24
        self.create_oval(cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer, outline=lcd_track, width=2)
        extent = -min(359.8, max(0.0, self.display_percent / 100.0 * 360.0))
        if extent < -0.5:
            self.create_arc(
                cx - r_outer,
                cy - r_outer,
                cx + r_outer,
                cy + r_outer,
                start=90,
                extent=extent,
                style="arc",
                outline=status_col,
                width=2,
            )

        r_disc = 17
        self.create_oval(cx - r_disc, cy - r_disc, cx + r_disc, cy + r_disc, outline=lcd_text, width=1.1)
        for offset_deg in (0.0, 120.0, 240.0):
            rad = math.radians(self._disc_angle + offset_deg)
            sx0 = cx + math.cos(rad) * 6.5
            sy0 = cy + math.sin(rad) * 6.5
            sx1 = cx + math.cos(rad) * 14.5
            sy1 = cy + math.sin(rad) * 14.5
            spoke_col = accent if (offset_deg == 0.0 and (self.is_playing or self.is_downloading)) else lcd_muted
            self.create_line(sx0, sy0, sx1, sy1, fill=spoke_col, width=1.3)
        self.create_oval(cx - 4.5, cy - 4.5, cx + 4.5, cy + 4.5, fill=lcd_bg, outline=lcd_text, width=1.1)

        div_x = ox0 + 78
        self.create_line(div_x, oy0 + 10, div_x, oy1 - 10, fill=lcd_track, width=1)

        lx = div_x + 16
        rx = ox1 - 16

        # Leitura principal em fonte DOT-MATRIX 5×7 real (off-white)
        val_w = draw_dot_matrix_text(
            self,
            lx,
            oy0 + 12,
            self.main_value,
            color=lcd_text,
            dot_step=3.1,
            dot_radius=1.1,
            anchor="nw",
        )
        self.create_text(
            lx + val_w + 10,
            oy0 + 30,
            text=self.limit_label,
            fill=lcd_muted,
            font=(FONT_UI, FONT_SIZE_SM, FONT_WEIGHT_NORMAL),
            anchor="w",
        )

        # Status lamp dot-matrix compacto à direita
        if self.status_level == "over":
            pulse = 0.5 + 0.5 * math.sin(self._pulse_phase)
            lamp_text = "OVER"
            lamp_col = accent if pulse > 0.35 else lcd_muted
        elif self.is_downloading:
            pulse = 0.5 + 0.5 * math.sin(self._pulse_phase)
            lamp_text = "SYNC"
            lamp_col = accent if pulse > 0.35 else lcd_muted
        elif self.is_playing:
            lamp_text = "PLAY"
            lamp_col = accent
        else:
            lamp_text = "IDLE"
            lamp_col = lcd_muted

        draw_dot_matrix_text(
            self,
            rx,
            oy0 + 14,
            lamp_text,
            color=lamp_col,
            dot_step=1.8,
            dot_radius=0.68,
            anchor="ne",
        )

        # Linha secundária no LCD
        self.create_text(
            lx,
            oy0 + 47,
            text=self.remaining_text,
            fill=status_col,
            font=(FONT_UI, FONT_SIZE_SM, FONT_WEIGHT_BOLD),
            anchor="w",
        )
        self.create_text(
            rx,
            oy0 + 47,
            text=f"{self.track_count:02d} TRK · {self.secondary_label}",
            fill=lcd_muted,
            font=(FONT_UI, FONT_SIZE_SM, FONT_WEIGHT_NORMAL),
            anchor="e",
        )

        # Barra fina OLED com easing suave
        bx0, bx1 = lx, rx
        by0, by1 = oy1 - 18, oy1 - 14
        bw = max(60.0, bx1 - bx0)
        self.create_rectangle(bx0, by0, bx1, by1, fill=lcd_track, outline="")
        fill_ratio = min(1.0, max(0.0, self.display_percent / 100.0))
        if fill_ratio > 0.002:
            self.create_rectangle(bx0, by0, bx0 + bw * fill_ratio, by1, fill=status_col, outline="")

        m85 = bx0 + bw * 0.85
        self.create_line(m85, by0 - 2, m85, by1 + 2, fill=_token_str(pk, "lcd_warn"), width=1)
        for pct, lbl, anchor in ((0, "0", "w"), (50, "50", "center"), (85, "85", "center"), (100, "100%", "e")):
            tx = bx0 + bw * (pct / 100.0)
            self.create_text(
                tx,
                oy1 - 6,
                text=lbl,
                fill=lcd_muted,
                font=(FONT_UI, FONT_SIZE_SM, FONT_WEIGHT_NORMAL),
                anchor=anchor,
            )


class TonalProgressTrack(tk.Canvas):
    """Trilha fina rebaixada para progresso de captura/download."""

    def __init__(
        self,
        master: tk.Misc,
        width: int = 128,
        height: int = 8,
        palette_key: str = DEFAULT_PALETTE,
    ) -> None:
        super().__init__(
            master,
            width=width,
            height=height,
            bg=_token_str(palette_key, "bg"),
            highlightthickness=0,
            bd=0,
        )
        self._width = width
        self._height = height
        self._palette_key = palette_key
        self._mode = "determinate"
        self._target = 0.0
        self._display = 0.0
        self._phase = 0.0
        self._render()

    def apply_palette(self, palette_key: str) -> None:
        self._palette_key = palette_key
        self.configure(bg=_token_str(palette_key, "bg"))
        self._render()

    def set_progress(self, ratio: float) -> None:
        self._mode = "determinate"
        self._target = min(1.0, max(0.0, ratio))
        self._render()

    def start_indeterminate(self) -> None:
        self._mode = "indeterminate"
        self._phase = 0.0
        self._render()

    def stop(self) -> None:
        self._mode = "determinate"
        self._render()

    def tick(self) -> None:
        if self._mode == "indeterminate":
            self._phase = (self._phase + 0.06) % 1.0
            self._render()
            return
        diff = self._target - self._display
        if abs(diff) > 0.004:
            self._display += diff * 0.25
            self._render()
        elif self._display != self._target:
            self._display = self._target
            self._render()

    def _render(self) -> None:
        pk = self._palette_key
        self.delete("all")
        self.create_rectangle(
            0,
            0,
            self._width - 1,
            self._height - 1,
            fill=_token_str(pk, "recess"),
            outline=_token_str(pk, "hairline"),
            width=1,
        )
        inner_w = self._width - 4
        if self._mode == "determinate":
            if self._display > 0.005:
                self.create_rectangle(
                    2,
                    2,
                    2 + inner_w * self._display,
                    self._height - 2,
                    fill=_token_str(pk, "accent"),
                    outline="",
                )
        else:
            seg_w = inner_w * 0.26
            pos = 0.5 - 0.5 * math.cos(self._phase * 2.0 * math.pi)
            x0 = 2 + (inner_w - seg_w) * pos
            self.create_rectangle(
                x0,
                2,
                x0 + seg_w,
                self._height - 2,
                fill=_token_str(pk, "accent"),
                outline="",
            )


class LEDDotRow(tk.Canvas):
    """Linha de pontos estilo LED usada no empty state do Track Sequencer."""

    def __init__(
        self,
        master: tk.Misc,
        count: int = 7,
        active_index: int = 3,
        palette_key: str = DEFAULT_PALETTE,
        surface_key: str = "panel",
    ) -> None:
        self._count = count
        self._active_index = active_index
        self._palette_key = palette_key
        self._surface_key = surface_key
        width = count * 16
        height = 12
        super().__init__(
            master,
            width=width,
            height=height,
            bg=_token_str(palette_key, surface_key),
            highlightthickness=0,
            bd=0,
        )
        self._width = width
        self._height = height
        self._render()

    def apply_palette(self, palette_key: str) -> None:
        self._palette_key = palette_key
        self.configure(bg=_token_str(palette_key, self._surface_key))
        self._render()

    def _render(self) -> None:
        pk = self._palette_key
        self.delete("all")
        step = self._width / self._count
        cy = self._height / 2.0
        r = 3.0
        for i in range(self._count):
            cx = i * step + step / 2.0
            if i == self._active_index:
                self.create_oval(
                    cx - r,
                    cy - r,
                    cx + r,
                    cy + r,
                    fill=_token_str(pk, "accent"),
                    outline="",
                )
            else:
                self.create_oval(
                    cx - r,
                    cy - r,
                    cx + r,
                    cy + r,
                    fill="",
                    outline=_token_str(pk, "border"),
                    width=1.2,
                )
