#!/usr/bin/env python3
"""Monta o pôster TA DE BRINCADEIRA com a FOTO ORIGINAL da reportagem.

Reutiliza a identidade de make_poster.py: foto real em cima, bloco
azul-marinho, selo "TA DE BRINCADEIRA" em amarelo, manchete gigante em
branco, crédito da fonte no rodapé. Nada aqui é gerado por IA: a foto
vem da própria matéria.

Uso:
    python build_poster.py --foto foto.jpg --manchete "R$ 708 MILHÕES" \\
        --subtitulo "PGR denuncia deputado e ex-ministro no STF" \\
        --fonte "Revista Oeste" --saida poster.jpg
"""
import argparse
import os

from PIL import Image, ImageDraw, ImageFont

NAVY = (10, 22, 48)
YELLOW = (255, 214, 0)
WHITE = (255, 255, 255)
GREY = (180, 190, 210)


def font(size, bold=True):
    cands = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        if bold
        else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
        if bold
        else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in cands:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def wrap_text(draw, text, fnt, max_w):
    words, lines, cur = text.split(), [], ""
    for word in words:
        trial = (cur + " " + word).strip()
        if draw.textlength(trial, font=fnt) <= max_w:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def fit_lines(draw, text, max_w, sizes, max_lines):
    """Tenta os tamanhos do maior para o menor; devolve (fonte, linhas)."""
    for size in sizes:
        fnt = font(size)
        lines = wrap_text(draw, text, fnt, max_w)
        if len(lines) <= max_lines and all(
            draw.textlength(line, font=fnt) <= max_w for line in lines
        ):
            return fnt, lines
    fnt = font(sizes[-1])
    return fnt, wrap_text(draw, text, fnt, max_w)


def build(photo_path, headline, subtitle, source, out, w=1080, h=1350, photo_h=640):
    foto = Image.open(photo_path).convert("RGB")
    tw, th = foto.size
    scale = max(w / tw, photo_h / th)
    nw, nh = int(tw * scale + 0.5), int(th * scale + 0.5)
    foto = foto.resize((nw, nh), Image.LANCZOS)
    x = (nw - w) // 2
    y = (nh - photo_h) // 2
    foto = foto.crop((x, y, x + w, y + photo_h))

    img = Image.new("RGB", (w, h), NAVY)
    img.paste(foto, (0, 0))
    d = ImageDraw.Draw(img)
    # faixa amarela separando foto do texto
    d.rectangle([0, photo_h, w, photo_h + 10], fill=YELLOW)

    y0 = photo_h + 40
    # selo
    f_selo = font(44)
    d.text((60, y0), "TA DE BRINCADEIRA", font=f_selo, fill=YELLOW)
    y0 += 80
    # manchete (auto-ajuste de tamanho)
    f_head, lines = fit_lines(d, headline, w - 120, [96, 88, 80, 72, 64, 56], 3)
    for line in lines:
        d.text((60, y0), line, font=f_head, fill=WHITE)
        y0 += int(f_head.size * 1.1)
    y0 += 20
    # subtítulo
    if subtitle:
        f_sub, slines = fit_lines(d, subtitle, w - 120, [48, 44, 40, 36], 3)
        for line in slines:
            d.text((60, y0), line, font=f_sub, fill=WHITE)
            y0 += int(f_sub.size * 1.2)
    # rodapé com a fonte
    f_foot = font(36)
    d.text((60, h - 90), f"Fonte: {source}", font=f_foot, fill=GREY)
    img.save(out, "JPEG", quality=92)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--foto", required=True)
    ap.add_argument("--manchete", required=True)
    ap.add_argument("--subtitulo", default="")
    ap.add_argument("--fonte", required=True)
    ap.add_argument("--saida", required=True)
    ap.add_argument("--w", type=int, default=1080)
    ap.add_argument("--h", type=int, default=1350)
    ap.add_argument("--photo-h", type=int, default=640)
    args = ap.parse_args()
    print("ok", build(args.foto, args.manchete, args.subtitulo, args.fonte,
                      args.saida, args.w, args.h, args.photo_h))
