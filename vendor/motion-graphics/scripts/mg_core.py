"""
mg_core.py - shared primitives for the Renom motion graphics engine.

Easing, colour, fonts, supersampled drawing helpers, the masked-reveal primitive, style presets /
design tokens, the source->output time map (for cuts) and face-track lookup.
"""
import functools, json, math, os, random, re, subprocess
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))
FONT_DIR = os.path.join(ROOT, "assets", "fonts")
MODEL_DIR = os.path.join(ROOT, "assets", "models")
SS = 2  # draw at 2x then reduce: anti-aliased shapes and sub-pixel motion

# ----------------------------------------------------------------------------- easing
def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def lerp(a, b, t): return a + (b - a) * t
def ease_out_cubic(x): x = clamp(x); return 1 - (1 - x) ** 3
def ease_in_cubic(x): x = clamp(x); return x ** 3
def ease_in_out(x): x = clamp(x); return 4 * x ** 3 if x < .5 else 1 - (-2 * x + 2) ** 3 / 2
def ease_out_back(x, s=1.25): x = clamp(x); return 1 + (s + 1) * (x - 1) ** 3 + s * (x - 1) ** 2
def ease_out_expo(x): x = clamp(x); return 1.0 if x >= 1 else 1 - 2 ** (-10 * x)
def ease_out_quint(x): x = clamp(x); return 1 - (1 - x) ** 5
def ease_out_quart(x): x = clamp(x); return 1 - (1 - x) ** 4

# ----------------------------------------------------------------------------- style presets (design tokens)
BASE_TOKENS = {
    "bg": "#121519", "panel": "#161B22", "panel_alpha": 232, "accent": "#B89B5E", "text": "#FFFFFF",
    "muted": "#A7B0BC", "negative": "#B4584F", "positive": "#5E9C76", "neutral": "#5B6675", "grid": "#FFFFFF22",
    "font_display": "InterDisplay-Bold.otf", "font_bold": "Inter-Bold.otf", "font_semibold": "Inter-SemiBold.otf",
    "font_regular": "Inter-Medium.otf", "radius": 10, "logo": None,
    "intro": 0.45, "outro": 0.35, "stagger": 0.12, "reveal": "mask", "transition": "dissolve", "transition_time": 0.35,
    "caption_style": "highlight", "caption_upper": None, "caption_size": None, "zoom_scale": 1.12,
    "headline_size": 88, "shadow": 0.28,
    # light "card" surface (ivory UI cards, ledger cards, prompt bars) and the extra type roles
    "card": "#F2EFE4", "ink": "#1C3229", "ink_muted": "#55645A", "overlay_surface": "dark",
    "font_serif": "BodoniModa-Medium.ttf", "font_serif_italic": "PlayfairDisplay-Italic.ttf",
    "font_heavy": "InterDisplay-Black.otf", "font_mono": "IBMPlexMono-Medium.ttf", "font_mono_bold": "IBMPlexMono-SemiBold.ttf",
    "caption_font": None, "caption_bg": None,
    # social-reel tokens (references/style-social-reels.md)
    "font_key": "font_display", "glow": 0.55, "ink_accent": "#1C3229", "chip": "#B8D4AC", "paper": "#D9D2C5",
    "canvas_light": "#FFFFFF", "canvas_dark": "#050505", "grid_light": "#ECECEC", "grid_dark": "#2E2E2E",
    "grid_size": 132, "card_radius": 30,
}
STYLES = {
    # restrained motion, elegant type, neutral tones: default for advisor commentary
    "executive_minimalist": {},
    # precise data treatments; same restraint, slightly more contrast for numbers
    "financial_intelligence": {"accent": "#C2A363", "headline_size": 84},
    # documentary pacing, expressive full-screen statements
    "cinematic_editorial": {"bg": "#0B0C0E", "font_display": "InterDisplay-ExtraBold.otf", "intro": 0.6, "outro": 0.45,
                            "stagger": 0.16, "transition_time": 0.5, "headline_size": 100, "caption_style": "plain"},
    # tighter pacing, bold legible emphasis
    # editorial publication look (references/style-contextual-editorial.md): forest / ivory / gold, Bodoni + Inter Black +
    # Playfair italic + IBM Plex Mono, fast scale-in entrances, hard cuts, forest caption strips, ivory cards over footage
    "contextual_editorial": {"bg": "#1C3229", "panel": "#1C3229", "panel_alpha": 246, "accent": "#C8BD88", "text": "#F2EFE4",
                             "muted": "#C8BD88", "negative": "#B64B43", "positive": "#91A391", "neutral": "#91A391",
                             "card": "#F2EFE4", "ink": "#1C3229", "ink_muted": "#55645A", "overlay_surface": "light",
                             "font_display": "BodoniModa-Medium.ttf", "font_bold": "Inter-Bold.otf", "radius": 6,
                             "intro": 0.28, "outro": 0.16, "stagger": 0.09, "reveal": "scale", "transition": "cut",
                             "transition_time": 0.0, "caption_style": "strip", "caption_upper": False,
                             "caption_font": "PlayfairDisplay-Medium.ttf", "zoom_scale": 1.15, "headline_size": 92, "shadow": 0.18},
    # Sage Proof (references/style-social-reels.md, reel A): near-black green, sage glow keywords, money counters,
    # polaroid boards on crumpled paper, growth charts, glass proof frames; running captions in the house style, sage accent
    "sage_proof": {"bg": "#0E1310", "panel": "#0E1310", "panel_alpha": 240, "accent": "#B8D4AC", "text": "#F4F6F1",
                   "muted": "#9AA79A", "positive": "#B8D4AC", "neutral": "#6F7C70", "card": "#E9EEE4", "ink": "#111A17",
                   "ink_muted": "#4F5B52", "chip": "#B8D4AC", "paper": "#D9D2C5", "ink_accent": "#2E4A36", "font_display": "InterDisplay-Bold.otf",
                   "font_key": "font_display", "radius": 18, "intro": 0.28, "outro": 0.15, "stagger": 0.1, "reveal": "scale",
                   "transition": "cut", "transition_time": 0.0, "caption_style": "highlight", "caption_upper": False,
                   "caption_size": None, "zoom_scale": 1.08, "headline_size": 110, "shadow": 0.3, "glow": 0.55},
    # Grid Stack (reel B): speaker in a rounded 16:9 card on a white or black grid board, 1-3 word Montserrat Black captions
    # beside the card, product screen recordings stacked below, hard cuts between light and dark boards
    "grid_stack": {"bg": "#FFFFFF", "panel": "#FFFFFF", "panel_alpha": 250, "accent": "#111111", "text": "#0B0B0B",
                   "muted": "#6B6B6B", "neutral": "#9A9A9A", "card": "#FFFFFF", "ink": "#0B0B0B", "ink_muted": "#6B6B6B",
                   "font_display": "Montserrat-Black.ttf", "font_bold": "Montserrat-ExtraBold.ttf", "radius": 24,
                   "intro": 0.12, "outro": 0.08, "stagger": 0.08, "reveal": "pop", "transition": "cut", "transition_time": 0.0,
                   "caption_style": "stack", "caption_upper": False, "caption_font": "Montserrat-Black.ttf", "caption_size": 84,
                   "zoom_scale": 1.1, "headline_size": 96, "shadow": 0.3, "overlay_surface": "light", "card_radius": 30},
    "high_retention_social": {"font_display": "InterDisplay-Black.otf", "accent": "#E3B341", "intro": 0.32, "outro": 0.25,
                              "stagger": 0.07, "reveal": "pop", "transition": "cut", "caption_style": "highlight",
                              "caption_upper": False, "zoom_scale": 1.18, "headline_size": 96},
}

# ---------------------------------------------------------------- legibility (Renom)
def rel_lum(c):
    """WCAG relative luminance (0 black .. 1 white) of a colour."""
    def ch(v):
        v /= 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = rgba(c)[:3]
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)

def contrast(l1, l2): return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)

def fit_contrast(c, bg_l, ratio=4.0, lighter=None):
    """The colour, darkened or lightened (hue kept) just enough to reach `ratio` against a background
    of luminance bg_l: darker on light backgrounds, lighter on dark ones (or as `lighter` says)."""
    if lighter is None: lighter = bg_l <= 0.179
    base = rgba(c); target = (255, 255, 255, 255) if lighter else (0, 0, 0, 255)
    for k in range(11):
        cc = mix(base, target, k / 10)
        if contrast(rel_lum(cc), bg_l) >= ratio: return "#%02X%02X%02X" % cc[:3]
    return "#%02X%02X%02X" % target[:3]

def add_halo(img, color, u, strength=0.75):
    """A soft backing glow in `color` around everything drawn on img (RGBA), so the text reads on any
    background: dark behind light text, light behind dark text."""
    a = img.getchannel("A")
    m = a.filter(ImageFilter.GaussianBlur(4 * u)).point(lambda v: min(255, v * 6))
    m = m.filter(ImageFilter.GaussianBlur(9 * u)).point(lambda v: int(v * strength))
    out = Image.new("RGBA", img.size, tuple(rgba(color)[:3]) + (0,)); out.putalpha(m)
    out.alpha_composite(img); return out

def add_shadow(img, u, strength=1.0):
    """Soft shadow stack under everything drawn on img (RGBA): a close one (down 2u, blur 3u, 45%) for edge
    definition and a wide one (blur 18u, 35%) for separation. Built from the alpha alone, so it stays neutral."""
    a = img.getchannel("A")
    near = Image.new("L", img.size, 0); near.paste(a, (0, int(round(2 * u))))
    near = near.filter(ImageFilter.GaussianBlur(3 * u)).point(lambda v: int(v * 0.45 * strength))
    wide = a.filter(ImageFilter.GaussianBlur(18 * u)).point(lambda v: int(min(255, v * 1.6) * 0.35 * strength))
    from PIL import ImageChops
    out = Image.new("RGBA", img.size, (0, 0, 0, 0)); out.putalpha(ImageChops.lighter(near, wide))
    out.alpha_composite(img); return out

def surface_tokens(T, surface):
    """Tokens for drawing on a light card surface (ivory card, forest ink) or the default dark surface."""
    if surface != "light": return T
    L = dict(T)
    L.update({"bg": T["card"], "panel": T["card"], "panel_alpha": 250, "text": T["ink"], "muted": T["ink_muted"],
              "neutral": mix(T["card"], T["ink"], 0.35), "node_fill": T["ink"], "node_text": T["card"], "_surface": "light"})
    return L

def tokens_for(style, brand):
    t = dict(BASE_TOKENS); t.update(STYLES.get(style or "executive_minimalist", {}))
    b = dict(brand or {})
    if "primary" in b and "panel" not in b: b["panel"] = b["primary"]   # v1 brand key
    t.update({k: v for k, v in b.items() if v is not None})
    return t

# ----------------------------------------------------------------------------- colour / fonts
def rgba(c, a=255):
    if c is None: return (0, 0, 0, 0)
    if isinstance(c, (list, tuple)): return tuple(c) if len(c) == 4 else (*c, a)
    c = c.lstrip("#")
    if len(c) == 3: c = "".join(ch * 2 for ch in c)
    if len(c) == 8: return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4, 6))
    return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), a)

def mix(c1, c2, t):
    a, b = rgba(c1), rgba(c2); return tuple(int(lerp(a[i], b[i], t)) for i in range(4))

@functools.lru_cache(maxsize=512)
def font(name, size):
    size = max(1, int(round(size)))
    for cand in (name, os.path.join(FONT_DIR, str(name))):
        if cand and os.path.isfile(cand): return ImageFont.truetype(cand, size)
    try: return ImageFont.truetype(name, size)
    except Exception: return ImageFont.truetype(os.path.join(FONT_DIR, "Inter-Bold.otf"), size)

def tw(f, s): return f.getlength(s) if s else 0
def asc(f): return f.getmetrics()[0]
def lh(f): a, d = f.getmetrics(); return a + d

def wrap(f, text, maxw):
    out = []
    for para in str(text).split("\n"):
        words, cur = para.split(), ""
        for w in words:
            t = (cur + " " + w).strip()
            if cur and f.getlength(t) > maxw: out.append(cur); cur = w
            else: cur = t
        out.append(cur)
    out = [l for l in out if l is not None]
    # no widows: pull a word down when the last line is a lone word under a longer line
    if len(out) >= 2 and len(out[-1].split()) == 1 and len(out[-2].split()) >= 3:
        a = out[-2].split(); cand = " ".join([a[-1], out[-1]])
        if f.getlength(cand) <= maxw: out[-2] = " ".join(a[:-1]); out[-1] = cand
    return out

def fit_font(name, size, text, maxw, max_lines, min_size=24):
    while True:
        f = font(name, size); lines = wrap(f, text, maxw)
        if (len(lines) <= max_lines and all(f.getlength(l) <= maxw for l in lines)) or size <= min_size: return f, lines
        size *= 0.92

# ----------------------------------------------------------------------------- drawing (coords in SS space)
def comp(base, layer, xy, alpha=1.0):
    if alpha <= 0.002 or layer.width == 0 or layer.height == 0: return
    if alpha < 0.998:
        layer = layer.copy(); layer.putalpha(layer.getchannel("A").point(lambda v: int(v * alpha)))
    base.alpha_composite(layer, (int(round(xy[0])), int(round(xy[1]))))

def rect(base, box, fill, radius=0, alpha=1.0, outline=None, width=0):
    x0, y0, x1, y1 = [int(round(v)) for v in box]
    w, h = x1 - x0, y1 - y0
    if w <= 0 or h <= 0 or alpha <= 0.002: return
    if radius <= 0 and outline is None and (fill[3] if len(fill) == 4 else 255) * alpha >= 254.5:
        base.paste(tuple(fill[:3]) + (255,), (x0, y0, x1, y1)); return   # opaque fast path
    lay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    r = int(max(0, min(radius, w // 2, h // 2)))
    ImageDraw.Draw(lay).rounded_rectangle((0, 0, w - 1, h - 1), radius=r, fill=fill, outline=outline, width=int(width))
    comp(base, lay, (x0, y0), alpha)

def shadow(base, box, radius, blur, alpha=0.3):
    if alpha <= 0.01: return
    x0, y0, x1, y1 = box; pad = int(blur * 2)
    w, h = int(x1 - x0) + pad * 2, int(y1 - y0) + pad * 2
    if w <= 2 * pad or h <= 2 * pad: return
    lay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(lay).rounded_rectangle((pad, pad, w - pad, h - pad), radius=int(radius), fill=(0, 0, 0, 255))
    comp(base, lay.filter(ImageFilter.GaussianBlur(blur)), (x0 - pad, y0 - pad + blur * 0.35), alpha)

def line(base, pts, fill, width, alpha=1.0):
    if alpha <= 0.002 or len(pts) < 2: return
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]; m = int(width) + 4
    x0, y0 = int(min(xs)) - m, int(min(ys)) - m
    lay = Image.new("RGBA", (int(max(xs)) - x0 + m, int(max(ys)) - y0 + m), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay); P = [(x - x0, y - y0) for x, y in pts]
    d.line(P, fill=fill, width=int(width), joint="curve")
    r = width / 2
    for x, y in (P[0], P[-1]): d.ellipse((x - r, y - r, x + r, y + r), fill=fill)
    comp(base, lay, (x0, y0), alpha)

def arrow(base, a, b, fill, width, head, alpha=1.0, p=1.0):
    """Line from a to b drawn to fraction p, arrowhead once p>0.85."""
    if p <= 0: return
    bx, by = lerp(a[0], b[0], p), lerp(a[1], b[1], p)
    line(base, [a, (bx, by)], fill, width, alpha)
    if p > 0.85:
        ang = math.atan2(b[1] - a[1], b[0] - a[0]); k = clamp((p - 0.85) / 0.15)
        pts = [(bx, by), (bx - head * math.cos(ang - 0.45), by - head * math.sin(ang - 0.45)),
               (bx - head * math.cos(ang + 0.45), by - head * math.sin(ang + 0.45))]
        mx, my = int(min(p[0] for p in pts)) - 2, int(min(p[1] for p in pts)) - 2
        lay = Image.new("RGBA", (int(max(p[0] for p in pts)) - mx + 3, int(max(p[1] for p in pts)) - my + 3), (0, 0, 0, 0))
        ImageDraw.Draw(lay).polygon([(x - mx, y - my) for x, y in pts], fill=fill)
        comp(base, lay, (mx, my), alpha * k)

def text_layer(s, f, fill, stroke=0, stroke_fill=(0, 0, 0, 255), shadow_px=0):
    b = f.getbbox(s, stroke_width=stroke)
    pad = stroke + shadow_px * 3 + 2
    lay = Image.new("RGBA", (max(1, b[2] - b[0] + pad * 2), max(1, b[3] - b[1] + pad * 2)), (0, 0, 0, 0))
    org = (pad - b[0], pad - b[1])
    if shadow_px:
        sh = Image.new("RGBA", lay.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).text((org[0], org[1] + shadow_px), s, font=f, fill=(0, 0, 0, 170), stroke_width=stroke, stroke_fill=(0, 0, 0, 170))
        lay.alpha_composite(sh.filter(ImageFilter.GaussianBlur(shadow_px)))
    ImageDraw.Draw(lay).text(org, s, font=f, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)
    return lay, -org[0], -org[1]

def text(base, xy, s, f, fill, alpha=1.0, stroke=0, stroke_fill=(0, 0, 0, 255), shadow_px=0, scale=1.0, align="left"):
    """Draw s with its pen origin (top of ascent box) at xy. align: left|center|right relative to x."""
    if not s or alpha <= 0.002: return
    lay, ox, oy = text_layer(s, f, fill, stroke, stroke_fill, shadow_px)
    x, y = xy; w = tw(f, s)
    if align == "center": x -= w / 2
    elif align == "right": x -= w
    if abs(scale - 1.0) > 1e-3 and scale > 0:
        cx, cy = x + w / 2, y + asc(f) / 2
        lay = lay.resize((max(1, int(lay.width * scale)), max(1, int(lay.height * scale))), Image.LANCZOS)
        ox, oy = ox * scale, oy * scale; x = cx - w / 2 * scale; y = cy - asc(f) / 2 * scale
    comp(base, lay, (x + ox, y + oy), alpha)

def glow_text(base, xy, s, f, fill, glow=None, glow_px=0, glow_a=0.6, alpha=1.0, align="left", scale=1.0):
    """Text with a soft bloom (same colour, or `glow`) behind it. The bloom is a solid colour layer with a
    blurred alpha mask (blurring straight RGBA would pull the colour toward black: a white glow went grey)."""
    if not s or alpha <= 0.002: return
    if glow_px > 0 and glow_a > 0:
        lay, ox, oy = text_layer(s, f, (255, 255, 255, 255))
        pad = int(glow_px * 3); m = Image.new("L", (lay.width + pad * 2, lay.height + pad * 2), 0)
        m.paste(lay.getchannel("A"), (pad, pad)); m = m.filter(ImageFilter.GaussianBlur(glow_px))
        big = Image.new("RGBA", m.size, tuple(rgba(glow if glow is not None else fill)[:3]) + (0,)); big.putalpha(m)
        x, y = xy; w = tw(f, s)
        if align == "center": x -= w / 2
        elif align == "right": x -= w
        if abs(scale - 1) > 1e-3 and scale > 0:
            cx, cy = x + w / 2, y + asc(f) / 2
            big = big.resize((max(1, int(big.width * scale)), max(1, int(big.height * scale))), Image.LANCZOS)
            comp(base, big, (cx + (x + ox - pad - cx) * scale, cy + (y + oy - pad - cy) * scale), alpha * glow_a)
        else:
            comp(base, big, (x + ox - pad, y + oy - pad), alpha * glow_a)
    text(base, xy, s, f, fill, alpha, scale=scale, align=align)

# ----------------------------------------------------------------------------- crumpled-paper board (reel A)
_PAPER = {}
def paper_texture(w, h, color, seed=3):
    key = (w, h, color)
    if key in _PAPER: return _PAPER[key]
    import numpy as np
    rng = np.random.default_rng(seed)
    def noise(sw, sh, amp):
        small = Image.fromarray((rng.random((sh, sw)) * 255).astype("uint8"))
        return (np.asarray(small.resize((w, h), Image.BICUBIC), dtype=np.float32) - 127.5) / 127.5 * amp
    # crumpled paper = angular facets, each tilted toward or away from the light, with soft fold lines between them
    sw, sh_ = max(8, w // 6), max(8, h // 6)
    pts = rng.random((70, 2)) * [sw, sh_]; shade = rng.normal(0, 1, 70)
    yy, xx = np.mgrid[0:sh_, 0:sw]; best = np.full((sh_, sw), 1e18); sec = np.full((sh_, sw), 1e18); idx = np.zeros((sh_, sw), int)
    for i, (px, py) in enumerate(pts):
        d2 = (xx - px) ** 2 + (yy - py) ** 2; closer = d2 < best
        sec = np.where(closer, best, np.minimum(sec, d2)); idx = np.where(closer, i, idx); best = np.where(closer, d2, best)
    fac = shade[idx] * 3.2 + ((xx - pts[idx, 0]) * np.cos(shade[idx] * 3) + (yy - pts[idx, 1]) * np.sin(shade[idx] * 3)) * 0.18
    edge = np.clip(1 - (np.sqrt(sec) - np.sqrt(best)) / 3.0, 0, 1) * -3.0
    lo = Image.fromarray(((fac + edge) * 4 + 128).clip(0, 255).astype("uint8")).resize((w, h), Image.BICUBIC).filter(ImageFilter.GaussianBlur(max(1, w / 320)))
    n = (np.asarray(lo, dtype=np.float32) - 128) / 4 + noise(max(2, w // 300), max(2, h // 300), 5) + noise(w // 3, h // 3, 2.5)
    base = np.array(rgba(color)[:3], dtype=np.float32)
    arr = (base[None, None, :] + n[..., None]).clip(0, 255).astype("uint8")
    im = Image.fromarray(arr, "RGB").convert("RGBA"); _PAPER[key] = im
    return im


def masked(base, xy, s, f, fill, p, alpha=1.0, align="left", rise=0.9, stroke=0):
    """Masked rise: text slides up from behind an invisible edge at its own baseline box."""
    if not s or p <= 0 or alpha <= 0.002: return
    w = tw(f, s); x, y = xy
    if align == "center": x -= w / 2
    elif align == "right": x -= w
    H = lh(f); pad = int(H * 0.25) + stroke
    clip = Image.new("RGBA", (int(w + pad * 2), int(H + pad * 2)), (0, 0, 0, 0))
    off = (1 - ease_out_expo(p)) * H * rise
    text(clip, (pad, pad + off), s, f, fill, 1.0, stroke=stroke)
    comp(base, clip, (x - pad, y - pad), alpha * clamp(p * 3))

def scale_in(base, xy, s, f, fill, p, alpha=1.0, align="left", start=0.9, stroke=0):
    """Editorial entrance: scale 90%->100% with opacity, ease-out quart (150-350 ms)."""
    if not s or p <= 0 or alpha <= 0.002: return
    q = ease_out_quart(p)
    text(base, xy, s, f, fill, alpha * clamp(p * 1.6), stroke=stroke, scale=lerp(start, 1.0, q), align=align)

def reveal(base, xy, s, f, fill, p, alpha=1.0, align="left", mode="mask", stroke=0):
    if mode == "scale": return scale_in(base, xy, s, f, fill, p, alpha, align, stroke=stroke)
    if mode == "fade": return text(base, xy, s, f, fill, alpha * ease_out_cubic(p), align=align, stroke=stroke)
    return masked(base, xy, s, f, fill, p, alpha, align, stroke=stroke)

# ----------------------------------------------------------------------------- time map for cuts
class TimeMap:
    """Maps source seconds to output seconds after removing `cuts` (list of [a,b] source ranges)."""
    def __init__(self, duration, cuts=()):
        cs = sorted([(max(0.0, float(a)), min(duration, float(b))) for a, b in cuts if float(b) - float(a) > 0.02])
        merged = []
        for a, b in cs:
            if merged and a <= merged[-1][1] + 0.01: merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
            else: merged.append((a, b))
        self.cuts = merged; self.src_duration = duration
        keep, t = [], 0.0
        for a, b in merged:
            if a > t: keep.append((t, a))
            t = b
        if t < duration: keep.append((t, duration))
        self.keep = keep
        self.duration = sum(b - a for a, b in keep)

    def out(self, t):
        acc = 0.0
        for a, b in self.keep:
            if t < a: return acc
            if t <= b: return acc + (t - a)
            acc += b - a
        return acc

    def src(self, t_out):
        acc = 0.0
        for a, b in self.keep:
            if t_out <= acc + (b - a): return a + (t_out - acc)
            acc += b - a
        return self.src_duration

    def removed(self, t):
        return any(a < t < b for a, b in self.cuts)

def pause_cuts(words, max_gap=0.6, keep=0.25, lead=0.0, tail=None, duration=None):
    """Cuts that shorten every silence longer than max_gap down to `keep` seconds."""
    cuts = []
    for w0, w1 in zip(words, words[1:]):
        g = w1["start"] - w0["end"]
        if g > max_gap:
            a = w0["end"] + keep / 2; b = w1["start"] - keep / 2
            if b - a > 0.05: cuts.append([round(a, 3), round(b, 3)])
    if words and lead is not None and words[0]["start"] > max(lead, 0) + 0.3:
        cuts.insert(0, [0.0, round(words[0]["start"] - 0.25, 3)])
    if words and duration and tail is not None and duration - words[-1]["end"] > tail + 0.3:
        cuts.append([round(words[-1]["end"] + tail, 3), duration])
    return cuts

# ----------------------------------------------------------------------------- media helpers
def probe(path):
    j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries",
        "stream=codec_type,width,height,r_frame_rate:stream_side_data=rotation:format=duration", "-of", "json", path],
        capture_output=True, text=True, check=True).stdout)
    v = next(s for s in j["streams"] if s.get("codec_type") == "video")
    num, den = v["r_frame_rate"].split("/"); fps = float(num) / float(den or 1)
    w, h = int(v["width"]), int(v["height"]); rot = 0
    for sd in v.get("side_data_list", []) or []: rot = int(sd.get("rotation", 0) or 0)
    if abs(rot) in (90, 270): w, h = h, w
    return {"width": w, "height": h, "fps": round(fps, 3), "duration": float(j["format"]["duration"]),
            "aspect": "9:16" if h > w * 1.2 else ("1:1" if abs(w - h) < w * 0.2 else "16:9"),
            "has_audio": any(s.get("codec_type") == "audio" for s in j["streams"])}

def load_words(src, base_dir="."):
    if not src: return []
    if isinstance(src, list): return [dict(w) for w in src]
    p = src if os.path.isabs(src) else os.path.join(base_dir, src)
    if p.lower().endswith(".srt"): return srt_to_words(open(p, encoding="utf-8-sig").read())
    j = json.load(open(p)); ws = j["words"] if isinstance(j, dict) else j
    return [dict(w) for w in ws if str(w.get("word", "")).strip()]

def srt_to_words(txt):
    def ts(x):
        h, m, rest = x.replace(",", ".").split(":"); return int(h) * 3600 + int(m) * 60 + float(rest)
    words = []
    for block in re.split(r"\n\s*\n", txt.strip()):
        lines = block.strip().splitlines(); tl = next((l for l in lines if "-->" in l), None)
        if not tl: continue
        a, b = [ts(p.strip().split()[0]) for p in tl.split("-->")]
        toks = " ".join(lines[lines.index(tl) + 1:]).split(); total = sum(len(w) + 1 for w in toks) or 1; cur = a
        for w in toks:
            d = (b - a) * (len(w) + 1) / total; words.append({"word": w, "start": round(cur, 3), "end": round(cur + d, 3)}); cur += d
    return words

# ----------------------------------------------------------------------------- face track
class FaceTrack:
    """Face boxes over source time, normalised 0..1 in the source frame. Built by analyze.py (face_track.json)."""
    def __init__(self, samples):
        self.s = [(t, b) for t, b in samples]
    @classmethod
    def load(cls, path):
        if path and os.path.isfile(path):
            j = json.load(open(path)); return cls([(x[0], x[1:] if x[1] is not None else None) for x in j["samples"]])
        return cls([])
    def __bool__(self): return any(b for _, b in self.s)
    def at(self, t):
        if not self.s: return None
        best = min(self.s, key=lambda x: abs(x[0] - t))
        return best[1] if abs(best[0] - t) < 2.0 else None
    def median(self, a, b):
        bs = [x for t, x in self.s if a - 0.25 <= t <= b + 0.25 and x]
        if not bs: return None
        return [sorted(v[i] for v in bs)[len(bs) // 2] for i in range(4)]
    def union(self, a, b):
        bs = [x for t, x in self.s if a - 0.25 <= t <= b + 0.25 and x]
        if not bs: return None
        x0 = min(v[0] for v in bs); y0 = min(v[1] for v in bs)
        return [x0, y0, max(v[0] + v[2] for v in bs) - x0, max(v[1] + v[3] for v in bs) - y0]

def detect_faces(video, step=0.5, width=640):
    """Sample frames every `step` s and run the bundled YuNet detector. Returns samples [[t, x, y, w, h] | [t, None]]."""
    os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
    import cv2, numpy as np
    model = os.path.join(MODEL_DIR, "face_detection_yunet_2023mar.onnx")
    info = probe(video); W, H = info["width"], info["height"]; h = int(round(H * width / W)) // 2 * 2
    det = cv2.FaceDetectorYN.create(model, "", (width, h), 0.6)
    # Frames are read from ffmpeg one at a time, so memory stays flat however long the video is
    # (reading them all at once needed about 2.6 GB for 5 minutes of vertical video).
    size = width * h * 3
    p = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", video, "-vf", f"fps={1 / step},scale={width}:{h}",
                          "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE, bufsize=size)
    out = []; i = 0
    try:
        while True:
            buf = p.stdout.read(size)
            if len(buf) < size: break
            fr = np.frombuffer(buf, np.uint8).reshape(h, width, 3)
            _, f = det.detect(fr)
            t = round(i * step, 3); i += 1
            if f is None or len(f) == 0: out.append([t, None]); continue
            x, y, w_, h_ = [float(v) for v in max(f, key=lambda r: r[2] * r[3])[:4]]
            out.append([t, round(x / width, 4), round(y / h, 4), round(w_ / width, 4), round(h_ / h, 4)])
    finally:
        p.stdout.close(); p.wait()
    return out


# ----------------------------------------------------------------------------- subject segmentation (local)
class Segmenter:
    """Person matte with the bundled MediaPipe Selfie Segmentation model via LiteRT (pip install ai-edge-litert)."""
    def __init__(self, landscape=True):
        import numpy as np
        from ai_edge_litert.interpreter import Interpreter
        name = "selfie_segmentation_landscape.tflite" if landscape else "selfie_segmentation.tflite"
        self.np = np; self.it = Interpreter(model_path=os.path.join(MODEL_DIR, name)); self.it.allocate_tensors()
        self.i = self.it.get_input_details()[0]; self.o = self.it.get_output_details()[0]
        self.h, self.w = self.i["shape"][1:3]; self.prev = None
    def mask(self, rgb, smooth=0.5):
        """rgb: PIL RGB/RGBA image -> PIL 'L' matte at the same size (temporal smoothing across calls)."""
        np = self.np
        x = np.asarray(rgb.convert("RGB").resize((self.w, self.h), Image.BILINEAR), np.float32)[None] / 255.0
        self.it.set_tensor(self.i["index"], x); self.it.invoke(); m = self.it.get_tensor(self.o["index"])[0, :, :, 0]
        if self.prev is not None and smooth: m = smooth * self.prev + (1 - smooth) * m
        self.prev = m
        m = np.clip((m - 0.3) / 0.4, 0, 1); m = m * m * (3 - 2 * m)
        L = Image.fromarray((m * 255).astype(np.uint8)).resize(rgb.size, Image.BILINEAR)
        return L.filter(ImageFilter.GaussianBlur(max(1, rgb.size[0] / 900)))
    def reset(self): self.prev = None
