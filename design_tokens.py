"""MS-80 // Design Tokens (OP-1 Field & TP-7).

Arquivo único e canônico de tokens visuais do MusicSorter.
Nenhum outro módulo de interface (`te_widgets.py`, `main.py`, `token_showcase.py`)
deve declarar cores hex, tamanhos de fonte ou métricas mágicas fora deste arquivo.

Regras:
- Superfície padrão (`field`): porcelana/alumínio quente fosco (`#E6E4DE` / `#EDEBE5`),
  sem gradientes chamativos. Profundidade apenas com bisel sutil e sombra curta e suave.
- Texto: grafite (`#1A1A1A`) e cinza neutro (`#8A8A85`). Proibido azul-acinzentado.
- Acento ÚNICO: laranja TE (`#F2511B`), usado apenas em estado ativo/gravando/ação principal.
- Cores dos knobs (somente nos encoders): marinho, bege/tan, cinza e laranja.
- Preto SOMENTE dentro de pequenas telas emolduradas (LCD/OLED), com texto off-white dot-matrix.
- Tipografia: no máximo 2 famílias (`Cascadia Mono` para UI + dot-matrix 5×7 para LCD)
  e exatamente 3 tamanhos (`9`, `11`, `16`).
- Grid: espaçamentos múltiplos de `8px` (`8`, `16`, `24`, `32`), cantos `6–10px`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

# ---------------------------------------------------------------------------
# Tipografia Etapa 2 (Sans para rótulos/nomes, Mono só números, Dot-Matrix só LCD; 3 tamanhos)
# ---------------------------------------------------------------------------
FONT_SANS: Final[str] = "Segoe UI"
FONT_UI: Final[str] = "Cascadia Mono"
FONT_DOT_MATRIX: Final[str] = "DOT_MATRIX_5X7"

FONT_SIZE_SM: Final[int] = 10  # serigrafia do chassi e cabeçalhos
FONT_SIZE_MD: Final[int] = 13  # nomes de faixa (sans) e números/tempos (mono)
FONT_SIZE_LG: Final[int] = 18  # gravação do modelo MS-80

FONT_WEIGHT_NORMAL: Final[str] = "normal"
FONT_WEIGHT_BOLD: Final[str] = "bold"

FONT_SIZES: Final[tuple[int, int, int]] = (FONT_SIZE_SM, FONT_SIZE_MD, FONT_SIZE_LG)

# Espaço fino (thin space) para simular letter-spacing largo em Tkinter/CustomTkinter
_LETTER_GAP: Final[str] = "\u2009"


def spaced(text: str) -> str:
    """Retorna texto em caixa alta com letter-spacing largo para labels técnicos."""
    upper = text.upper()
    parts: list[str] = []
    for ch in upper:
        if ch == " ":
            parts.append("  ")
        else:
            parts.append(ch)
    return _LETTER_GAP.join(parts)


# ---------------------------------------------------------------------------
# Grid de 8px, raios (6–10px) e alturas padrão
# ---------------------------------------------------------------------------
SPACE_1: Final[int] = 8
SPACE_2: Final[int] = 16
SPACE_3: Final[int] = 24
SPACE_4: Final[int] = 32

RADIUS_SM: Final[int] = 6
RADIUS_MD: Final[int] = 8
RADIUS_LG: Final[int] = 10

HEIGHT_KEY: Final[int] = 32
HEIGHT_KEY_SM: Final[int] = 24
HEIGHT_PLAY_KEY: Final[int] = 28
HEIGHT_ROW: Final[int] = 40
HEIGHT_HEADER: Final[int] = 32
HEIGHT_DECK: Final[int] = 96
HEIGHT_STATUS: Final[int] = 32
WIDTH_SPEAKER: Final[int] = 96
WIDTH_ENCODER: Final[int] = 96

# ---------------------------------------------------------------------------
# Colunas fixas do Track Sequencer (compartilhadas entre Header e TrackRow)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class TrackColumnSpec:
    marker: int = 4
    handle: int = 24
    index: int = 40
    play: int = 40
    time: int = 72
    size: int = 80
    seq: int = 64
    delete: int = 40
    scrollbar_gutter: int = 16


TRACK_COLS: Final[TrackColumnSpec] = TrackColumnSpec()

# ---------------------------------------------------------------------------
# Sombra curta e suave (direcional, sem exagero)
# ---------------------------------------------------------------------------
SHADOW_OFFSET_Y_PX: Final[float] = 1.5
SHADOW_BLUR_PX: Final[float] = 1.2
KEY_PRESS_SINK_PX: Final[int] = 2

# ---------------------------------------------------------------------------
# Cores canônicas (neutras quentes — ZERO azul-acinzentado)
# ---------------------------------------------------------------------------
KNOB_COLORS: Final[dict[str, str]] = {
    "navy": "#1E2D4A",
    "tan": "#C4A484",
    "gray": "#8A8A85",
    "orange": "#F2511B",
}

LCD_TOKENS: Final[dict[str, str]] = {
    "lcd_bg": "#121210",
    "lcd_bezel": "#C5C2BA",
    "lcd_inner_rim": "#262623",
    "lcd_text": "#EFECE6",
    "lcd_muted": "#7D7B75",
    "lcd_track": "#242421",
    "lcd_ok": "#4CC38A",
    "lcd_warn": "#E5A93C",
    "lcd_over": "#F2511B",
}

PALETTES: Final[dict[str, dict[str, object]]] = {
    "field": {
        # Superfícies (porcelana/alumínio quente fosco)
        "bg": "#E6E4DE",
        "panel": "#EDEBE5",
        "panel_hover": "#F3F1EC",
        "recess": "#DDDAD2",
        "hairline": "#D2CFC7",
        "border": "#C5C2BA",
        "bevel_light": "#F7F6F2",
        "shadow_rgba": (26, 26, 24, 34),
        "inner_shadow_rgba": (26, 26, 24, 28),
        "hole_dark": "#3A3A37",
        "hole_rim": "#F7F6F2",
        # Texto (grafite + cinza neutro)
        "text": "#1A1A1A",
        "text_muted": "#8A8A85",
        # Acento ÚNICO (laranja TE)
        "accent": "#F2511B",
        "accent_hover": "#D94413",
        "accent_soft": "#F6E2DA",
        "accent_ink": "#EFECE6",
        # Scrollbar neutra
        "scroll": "#C2BFB7",
        "scroll_hover": "#A3A098",
        # Cores exclusivas dos encoders (OP-1)
        **{f"knob_{k}": v for k, v in KNOB_COLORS.items()},
        # Tela emoldurada (LCD/OLED)
        **LCD_TOKENS,
    },
    "xy": {
        # Acabamento escuro alternativo (carvão quente neutro — ZERO azul-acinzentado)
        "bg": "#1A1A18",
        "panel": "#222220",
        "panel_hover": "#2A2A27",
        "recess": "#141412",
        "hairline": "#2E2E2B",
        "border": "#383834",
        "bevel_light": "#343430",
        "shadow_rgba": (0, 0, 0, 96),
        "inner_shadow_rgba": (0, 0, 0, 110),
        "hole_dark": "#0E0E0C",
        "hole_rim": "#343430",
        # Texto
        "text": "#EFECE6",
        "text_muted": "#8A8A85",
        # Acento ÚNICO (laranja TE)
        "accent": "#F2511B",
        "accent_hover": "#D94413",
        "accent_soft": "#33211B",
        "accent_ink": "#EFECE6",
        # Scrollbar
        "scroll": "#3A3A36",
        "scroll_hover": "#52524D",
        # Cores exclusivas dos encoders (OP-1)
        **{f"knob_{k}": v for k, v in KNOB_COLORS.items()},
        # Tela emoldurada (LCD/OLED)
        **LCD_TOKENS,
        "lcd_bezel": "#383834",
    },
}

DEFAULT_PALETTE: Final[str] = "field"
