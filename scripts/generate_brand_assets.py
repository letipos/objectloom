#!/usr/bin/env python3
"""Deterministic Objectloom Field SVGs. No model or image tracing required.
Requires fonttools and cairosvg. Supply local Inter font files via arguments.
"""

import argparse
import json
import math
from pathlib import Path

import cairosvg
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

COLORS = {
    "ink": "#0E1116",
    "paper": "#F6F3EB",
    "sage": "#A3B18A",
    "forest": "#2F3B33",
    "clay": "#C9B39C",
    "mist": "#A9BCC8",
    "field_light": "#D9E1BC",
    "field_dark": "#526744",
}
CLAIM = "Same object. Infinite contexts."


def point(a, t, compact=False):
    # Star-shaped contours, radial interpolation between fixed superellipse and rotated ellipse.
    x, y = math.cos(a), math.sin(a)
    p = 4.5
    r0 = 92 / (abs(x) ** p + abs(y) ** p) ** (1 / p)
    u = (x - y) / math.sqrt(2)
    v = (x + y) / math.sqrt(2)
    r1 = 1 / math.sqrt((u / 260) ** 2 + (v / (145 if compact else 132)) ** 2)
    r = r0 + (r1 - r0) * t
    return r * x, r * y


def curve(t, compact=False, n=48):
    # Periodic cubic Hermite approximation, using central-difference tangents.
    step = 2 * math.pi / n
    eps = 1e-4
    pts = [point(i * step, t, compact) for i in range(n)]
    ds = [
        tuple(
            (a - b) / (2 * eps)
            for a, b in zip(
                point(i * step + eps, t, compact), point(i * step - eps, t, compact)
            )
        )
        for i in range(n)
    ]
    f = lambda p: " ".join(f"{v:.3f}" for v in p)
    out = ["M " + f(pts[0])]
    for i in range(n):
        j = (i + 1) % n
        c1 = tuple(x + step * d / 3 for x, d in zip(pts[i], ds[i]))
        c2 = tuple(x - step * d / 3 for x, d in zip(pts[j], ds[j]))
        out.append("C " + f(c1) + " " + f(c2) + " " + f(pts[j]))
    return " ".join(out) + " Z"


def field(cx, cy, scale, color, compact=False, micro=False):
    ts = (
        [0, 0.5, 1]
        if micro
        else (
            [0, 0.23, 0.47, 0.73, 1]
            if compact
            else [(i / 10) ** 1.25 for i in range(11)]
        )
    )
    return (
        f'<g transform="translate({cx} {cy}) scale({scale})" fill="none" stroke="{color}" stroke-linejoin="round">'
        + "".join(
            f'<path d="{curve(t, compact)}" stroke-width="{(14 if micro else (9 if compact else (2.8 - 0.8 * t))):.2f}"/>'
            for t in ts
        )
        + "</g>"
    )


def glyphs(font, value, x, baseline, size, fill, tracking=0):
    gs = font.getGlyphSet()
    cmap = font.getBestCmap()
    units = font["head"].unitsPerEm
    s = size / units
    paths = []
    pos = x
    for ch in value:
        name = cmap[ord(ch)]
        pen = SVGPathPen(gs)
        gs[name].draw(TransformPen(pen, (s, 0, 0, -s, pos, baseline)))
        d = pen.getCommands()
        if d:
            paths.append(f'<path d="{d}"/>')
        pos += font["hmtx"][name][0] * s + tracking
    return f'<g fill="{fill}">' + "".join(paths) + "</g>", pos


def svg(w, h, body, label, bg=None):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{label}"><title>{label}</title>'
        + (f'<rect width="100%" height="100%" fill="{bg}"/>' if bg else "")
        + body
        + "</svg>\n"
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bold-font", required=True)
    parser.add_argument("--regular-font", required=True)
    parser.add_argument(
        "--root", type=Path, default=Path(__file__).resolve().parents[1]
    )
    args = parser.parse_args()
    root = args.root / "assets" / "brand"
    logo = root / "logo"
    social = root / "social"
    fav = root / "favicon"
    for p in (logo, social, fav):
        p.mkdir(parents=True, exist_ok=True)
    bold, regular = TTFont(args.bold_font), TTFont(args.regular_font)
    C = COLORS

    def write(path, content):
        path.write_text(content, encoding="utf-8")

    def png(path, content, w, h=None):
        cairosvg.svg2png(
            bytestring=content.encode(),
            write_to=str(path),
            output_width=w,
            output_height=h,
        )

    def lockup(dark=True, claim=False, bg=False, sub=None):
        fg = C["paper"] if dark else C["ink"]
        fc = C["field_light"] if dark else C["field_dark"]
        body = field(170, 160, 0.68, fc, compact=bool(sub))
        word, end = glyphs(bold, "Objectloom", 337, 177 if claim else 191, 99, fg, -3.3)
        body += word
        if claim:
            body += glyphs(
                regular,
                CLAIM,
                342,
                229,
                35,
                C["sage"] if dark else C["field_dark"],
                0.15,
            )[0]
        if sub:
            accent = (
                {"Studio": C["sage"], "Engine": C["mist"], "Lab": C["clay"]}[sub]
                if dark
                else C["field_dark"]
            )
            body += f'<path d="M {end + 28} 122 v 85" stroke="{fg}" stroke-opacity=".35" stroke-width="2"/>'
            g, end = glyphs(regular, sub, end + 53, 185, 63, accent, -1)
            body += g
        w = math.ceil(end + 45)
        return svg(
            w,
            320,
            body,
            "Objectloom"
            + (" | " + sub if sub else "")
            + (" — " + CLAIM if claim else ""),
            (C["ink"] if dark else C["paper"]) if bg else None,
        )

    for dark in (True, False):
        mode = "dark" if dark else "light"
        fg = C["paper"] if dark else C["ink"]
        fc = C["field_light"] if dark else C["field_dark"]
        write(logo / f"lockup-{mode}.svg", lockup(dark))
        write(logo / f"hero-{mode}.svg", lockup(dark, True))
        write(
            logo / f"field-{mode}.svg",
            svg(440, 440, field(220, 220, 1, fc), "Objectloom Field"),
        )
        write(
            logo / f"field-compact-{mode}.svg",
            svg(440, 440, field(220, 220, 1, fc, True), "Objectloom Field compact"),
        )
        word, end = glyphs(bold, "Objectloom", 15, 112, 118, fg, -3.7)
        write(
            logo / f"wordmark-{mode}.svg",
            svg(math.ceil(end + 15), 150, word, "Objectloom"),
        )
        for sub in ("Studio", "Engine", "Lab"):
            write(logo / f"lockup-{sub.lower()}-{mode}.svg", lockup(dark, sub=sub))
    # Tiny optical favicon: fewer rings and stronger strokes, on a stable background.
    icon = svg(
        440,
        440,
        '<rect x="0" y="0" width="440" height="440" rx="88" fill="#0E1116"/>'
        + field(220, 220, 0.91, C["field_light"], True, True),
        "Objectloom favicon",
    )
    write(fav / "favicon.svg", icon)
    for size in (16, 32, 64, 180, 512):
        png(fav / f"favicon-{size}.png", icon, size, size)

    # Fixed canvas for GitHub Open Graph, no additional photography.
    def banner(w, h):
        # Align the visual center of the mark and the two-line wordmark.
        body = field(337, h / 2, 0.84, C["field_light"])
        g, _ = glyphs(bold, "Objectloom", 549, h / 2 + 12, 116, C["paper"], -3.8)
        body += g
        body += glyphs(regular, CLAIM, 554, h / 2 + 68, 38, C["sage"], 0.3)[0]
        return svg(w, h, body, "Objectloom — " + CLAIM, C["ink"])

    b = banner(1280, 640)
    write(social / "github-banner.svg", b)
    png(social / "github-banner.png", b, 2560, 1280)
    png(social / "social-preview.png", b, 1280, 640)
    png(social / "primary-logo-preview.png", lockup(True, bg=True), 2200)
    write(
        root / "brand-tokens.json",
        json.dumps(
            {
                "name": "Objectloom",
                "claim": CLAIM,
                "mark": "The Field",
                "colors": C,
                "typography": {
                    "family": "Inter",
                    "wordmark": "Inter Display SemiBold",
                    "claim": "Inter Regular",
                },
                "version": "1.0.0-draft",
            },
            indent=2,
        )
        + "\n",
    )


if __name__ == "__main__":
    main()
