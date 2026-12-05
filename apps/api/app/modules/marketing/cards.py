"""Artes dos posts do Estúdio de conteúdo, desenhadas com o Pillow.

Cada slide é uma imagem 1080x1350 (4:5, o formato que mais ocupa a tela no feed do Instagram):
nome da marca em cima, título grande, texto de apoio e o @perfil embaixo. Palavras entre
asteriscos no título (`*assim*`) saem na cor de destaque.

O tamanho das letras se ajusta sozinho: tenta o maior título que cabe e vai diminuindo.
"""

import io
import re
from functools import cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1350
MARGIN = 96
FONTS = Path(__file__).parent / "fonts"
TITLE_SIZES = (104, 92, 82, 72, 64, 56, 50)
BODY_SIZES = (42, 38, 34, 31)
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")

Color = tuple[int, int, int]
Token = tuple[str, bool, bool]  # (texto, em destaque?, espaço antes?)


@cache
def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / name), size)


def _title_font(size: int) -> ImageFont.FreeTypeFont:
    return _font("InterDisplay-SemiBold.otf", size)


def _body_font(size: int) -> ImageFont.FreeTypeFont:
    return _font("Inter-Regular.otf", size)


def _medium(size: int) -> ImageFont.FreeTypeFont:
    return _font("Inter-Medium.otf", size)


def rgb(value: str, fallback: str) -> Color:
    raw = value if HEX.match(value or "") else fallback
    return int(raw[1:3], 16), int(raw[3:5], 16), int(raw[5:7], 16)


def _mix(a: Color, b: Color, amount: float) -> Color:
    """Cor `a` misturada com `b` (amount = quanto de `a`). Serve para texto mais suave."""
    return (
        round(a[0] * amount + b[0] * (1 - amount)),
        round(a[1] * amount + b[1] * (1 - amount)),
        round(a[2] * amount + b[2] * (1 - amount)),
    )


def tokens(text: str) -> list[list[Token]]:
    """Parágrafos → pedaços de texto, marcando o que está entre *asteriscos*.

    "em *2 minutos*." vira [em][2][minutos][.], com o ponto grudado (sem espaço antes).
    """
    paragraphs: list[list[Token]] = []
    for paragraph in (text or "").split("\n"):
        out: list[Token] = []
        pending_space = False
        for i, segment in enumerate(paragraph.split("*")):
            accent = i % 2 == 1  # o que fica entre um par de asteriscos
            words = segment.split(" ")
            for j, word in enumerate(words):
                if j > 0:
                    pending_space = True
                if word:
                    out.append((word, accent, pending_space and bool(out)))
                    pending_space = False
        paragraphs.append(out)
    return paragraphs


def wrap(text: str, font: ImageFont.FreeTypeFont, width: int) -> list[list[Token]]:
    """Quebra o texto em linhas que cabem em `width` pixels."""
    space = font.getlength(" ")
    lines: list[list[Token]] = []
    for paragraph in tokens(text):
        line: list[Token] = []
        used = 0.0
        for piece, accent, spaced in paragraph:
            size = font.getlength(piece) + (space if spaced and line else 0)
            # Pedaço grudado (pontuação depois do destaque) nunca começa linha nova.
            if line and spaced and used + size > width:
                lines.append(line)
                line, used = [], 0.0
                size = font.getlength(piece)
            used += size
            line.append((piece, accent, spaced and bool(line)))
        lines.append(line)
    return lines


def _line_h(font: ImageFont.FreeTypeFont, factor: float) -> int:
    ascent, descent = font.getmetrics()
    return round((ascent + descent) * factor)


def _layout(
    title: str, body: str, width: int, height: int
) -> tuple[int, list[list[Token]], int, list[list[Token]]]:
    """Maior combinação título + texto que cabe na área. Devolve tamanhos e linhas."""
    for t_size in TITLE_SIZES:
        t_lines = wrap(title, _title_font(t_size), width)
        t_h = len(t_lines) * _line_h(_title_font(t_size), 1.08)
        for b_size in BODY_SIZES:
            b_lines = wrap(body, _body_font(b_size), width) if body.strip() else []
            b_h = len(b_lines) * _line_h(_body_font(b_size), 1.4)
            gap = 44 if b_lines else 0
            if t_h + gap + b_h <= height:
                return t_size, t_lines, b_size, b_lines
    # Não coube nem no menor: corta o texto de apoio.
    t_size, b_size = TITLE_SIZES[-1], BODY_SIZES[-1]
    t_lines = wrap(title, _title_font(t_size), width)
    room = height - len(t_lines) * _line_h(_title_font(t_size), 1.08) - 44
    keep = max(0, room // _line_h(_body_font(b_size), 1.4))
    b_lines = wrap(body, _body_font(b_size), width)[:keep]
    if b_lines:
        b_lines[-1] = [*b_lines[-1], ("…", False, False)]
    return t_size, t_lines, b_size, b_lines


def _draw_lines(
    draw: ImageDraw.ImageDraw,
    lines: list[list[Token]],
    font: ImageFont.FreeTypeFont,
    y: int,
    line_h: int,
    color: Color,
    accent: Color,
) -> int:
    space = font.getlength(" ")
    for line in lines:
        x = float(MARGIN)
        for piece, highlighted, spaced in line:
            x += space if spaced else 0
            draw.text((x, y), piece, font=font, fill=accent if highlighted else color)
            x += font.getlength(piece)
        y += line_h
    return y


def render_slide(
    *,
    title: str,
    body: str = "",
    brand: str = "",
    handle: str = "",
    bg: str = "#FFFFFF",
    fg: str = "#111827",
    accent: str = "#2563EB",
    index: int = 1,
    total: int = 1,
) -> bytes:
    """Desenha um slide e devolve o JPEG."""
    c_bg, c_fg, c_accent = rgb(bg, "#FFFFFF"), rgb(fg, "#111827"), rgb(accent, "#2563EB")
    soft = _mix(c_fg, c_bg, 0.72)
    img = Image.new("RGB", (W, H), c_bg)
    draw = ImageDraw.Draw(img)

    # Cabeçalho: barrinha de destaque + nome da marca.
    draw.rounded_rectangle((MARGIN, MARGIN, MARGIN + 56, MARGIN + 10), radius=5, fill=c_accent)
    if brand:
        draw.text((MARGIN, MARGIN + 34), brand[:60], font=_medium(32), fill=soft)

    # Rodapé: @perfil à esquerda; contador ou "arraste" à direita no carrossel.
    foot_y = H - MARGIN - 34
    if handle:
        draw.text((MARGIN, foot_y), handle[:40], font=_medium(30), fill=soft)
    if total > 1:
        right = "Arraste para o lado →" if index == 1 else f"{index}/{total}"
        font = _medium(30)
        draw.text(
            (W - MARGIN - font.getlength(right), foot_y),
            right,
            font=font,
            fill=c_accent if index == 1 else soft,
        )

    # Miolo: título + texto, centralizados na vertical dentro da área livre.
    top, bottom = MARGIN + 130, foot_y - 60
    width = W - 2 * MARGIN
    t_size, t_lines, b_size, b_lines = _layout(title, body, width, bottom - top)
    t_lh, b_lh = _line_h(_title_font(t_size), 1.08), _line_h(_body_font(b_size), 1.4)
    block = len(t_lines) * t_lh + (44 + len(b_lines) * b_lh if b_lines else 0)
    y = top + max(0, (bottom - top - block) // 2)
    y = _draw_lines(draw, t_lines, _title_font(t_size), y, t_lh, c_fg, c_accent)
    if b_lines:
        _draw_lines(draw, b_lines, _body_font(b_size), y + 44, b_lh, soft, c_accent)

    out = io.BytesIO()
    img.save(out, "JPEG", quality=90, optimize=True, progressive=True)
    return out.getvalue()
