"""
mg_social.py - creator-reel primitives from two reference edits (references/style-social-reels.md).

Registered into COMPONENTS on import:
  stat_caption   SP01/SP02  designed kinetic caption: small lead-in, oversized glowing keyword (rise | scatter | type | count),
                            trailing words typed in one by one. Also the "MAKING / $10,000 / a month" counter.
  pill_caption   SP03       uppercase caption line with one word in a cream pill that wipes open, then fills
  polaroids      SP04       full-screen crumpled-paper board; photo cards with label chips drop in from a blur
  growth_chart   SP05       "I've made $1,400,000": counter that tracks the head of a glowing area line, period chips, right axis
  proof_frame    SP06       glass selection frame with a tag over B-roll, plus a deposit-style notification (simulated UI)
Plus the GS canvas (grid_stack style): CanvasFrame, the grid board with a rounded window for the speaker card
(the base-video pass puts the speaker inside the window; see mograph.build_segments).
"""
import math, random, re
from PIL import Image, ImageDraw, ImageFilter
from mg_core import *
from mg_components import Component, Element, COMPONENTS, fmt_like
from mg_editorial import SIMULATED


# ----------------------------------------------------------------------------- helpers
def tracked(base, xy, s, f, fill, track, alpha=1.0):
    """Letter-spaced text (track in px between glyphs)."""
    x, y = xy
    for ch in s:
        text(base, (x, y), ch, f, fill, alpha); x += tw(f, ch) + track
def fmt_axis(fmt, v):
    """'$0.0M' -> $1.5M, '$0K' -> $750K, otherwise fmt_like."""
    f = fmt.rstrip()
    if "auto" in f:   # $375K, $750K, $1.1M, $1.5M (the reference chart's axis)
        pre = f.replace("auto", ""); av = abs(v)
        for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
            if av >= div:
                x = v / div; return pre + (f"{x:.1f}".rstrip("0").rstrip(".") if x < 100 else f"{x:.0f}") + suf
        return pre + f"{v:.0f}"
    if f.endswith(("M", "K", "B")):
        div = {"M": 1e6, "K": 1e3, "B": 1e9}[f[-1]]; s_ = fmt_like(f[:-1], v / div)
        return s_.replace(".0" + "", "") + f[-1] if s_.endswith(".0") else s_ + f[-1]
    return fmt_like(fmt, v)
def tracked_w(f, s, track): return sum(tw(f, ch) for ch in s) + track * max(0, len(s) - 1)


# ============================================================================ SP01/02 stat caption
class StatCaption(Component):
    """params: lead (small line above), key (the one phrase that matters), tail (small words typed in below),
    key_reveal: rise | scatter | type | count (count: key is a figure, counts up), count_time (s),
    lead_upper (false), lead_tracking (units), tail_align: left | right, align: left | center, size (key, units),
    glow (true), cues [lead, key, tail word 1, tail word 2 ...] absolute source seconds (the words as spoken)."""
    wants_panel = False
    width = (0.6, 0.84)
    full_width = (0.7, 0.84)
    def measure(self, maxw, maxh):
        p, u, k = self.p, self.u, self.k
        key = p.get("key", ""); self.key = key
        self.fk = self.F(self.T.get("font_key", "font_display"), p.get("size", 150))
        while tw(self.fk, key) > maxw and self.fk.size > 30: self.fk = font(self.T.get(self.T.get("font_key", "font_display")), self.fk.size * 0.92)
        sz = self.fk.size / (self.u * self.k)
        self.fs = self.F("font_regular", max(26, sz * 0.27))
        lead = p.get("lead", ""); self.lead = lead.upper() if p.get("lead_upper") else lead
        self.track = p.get("lead_tracking", 0) * u * k
        self.tail_words = (p.get("tail") or "").split()
        self.kw = tw(self.fk, key)
        self.lw = tracked_w(self.fs, self.lead, self.track) if self.lead else 0
        self.tl = wrap(self.fs, p.get("tail", ""), max(self.kw, maxw * 0.6)) if self.tail_words else []
        self.bw = max([self.kw, self.lw] + [tw(self.fs, l) for l in self.tl])
        g = 8 * u * k
        self.h = (lh(self.fs) + g if self.lead else 0) + asc(self.fk) + lh(self.fk) * 0.1 + (g + lh(self.fs) * len(self.tl) if self.tl else 0)
        n = 2 + len(self.tail_words)
        self.cue_list = self.cues(n, first=0.0, gap=0.22)
        if not p.get("cues"):  # natural cadence: lead, key right after, tail words at speech pace
            self.cue_list = [0.0, 0.12 if self.lead else 0.0] + [0.6 + 0.2 * i for i in range(len(self.tail_words))]
        self.settle_extra = max(1.0, p.get("count_time", 1.0) + 0.3) if p.get("key_reveal") == "count" else 0.9
        rnd = random.Random(sum(map(ord, key)) or 7); self.order = list(range(len(key))); rnd.shuffle(self.order)
        return self.bw, self.h

    def draw(self, img, ox, oy, t, a):
        p, u, k = self.p, self.u, self.k; cs = self.cue_list
        center = p.get("align") == "center"; cx = ox + self.bw / 2
        light = self.T.get("_surface") == "light"
        acc, fg = (self.col("ink_accent"), self.col("ink")) if light else (self.col("accent"), self.col("text"))
        glow_px = 14 * u * k if (p.get("glow", True) and not light) else 0; ga = float(self.T.get("glow", 0.55))
        y = oy
        if self.lead:
            q = clamp((t - cs[0]) / 0.25); x = cx - self.lw / 2 if center else ox
            tracked(img, (x, y + (1 - ease_out_cubic(q)) * 14 * u * k), self.lead, self.fs, fg, self.track, a * q)
            y += lh(self.fs) + 8 * u * k
        kx = cx - self.kw / 2 if center else ox
        t0 = cs[1]; mode = p.get("key_reveal", "rise"); key = self.key
        if t >= t0:
            if mode == "scatter":  # letters land in random order, each from a soft blur-scale; bloom arrives last
                xs = [kx + tw(self.fk, key[:i]) for i in range(len(key))]
                step = 0.32 / max(1, len(key))
                for rank, i in enumerate(self.order):
                    q = clamp((t - t0 - rank * step) / 0.14)
                    if q <= 0 or key[i] == " ": continue
                    text(img, (xs[i], y), key[i], self.fk, acc, a * q, scale=lerp(1.25, 1.0, ease_out_cubic(q)))
                gq = clamp((t - t0 - 0.32) / 0.25)
                if gq > 0: glow_text(img, (kx, y), key, self.fk, acc, glow_px=glow_px, glow_a=ga, alpha=a * gq)
            elif mode == "type":
                n = int(len(key) * clamp((t - t0) / max(0.15, 0.045 * len(key)))) or 1
                glow_text(img, (kx, y), key[:n], self.fk, acc, glow_px=glow_px, glow_a=ga, alpha=a)
            elif mode == "count":
                m = re.match(r"^(.*?)(-?[\d,]*\.?\d+)(.*)$", key)
                q = clamp((t - t0) / p.get("count_time", 1.0))
                s = fmt_like(key, float(m.group(2).replace(",", "")) * ease_out_expo(q)) if (m and q < 1) else key
                w = tw(self.fk, s); sx = cx - w / 2 if center else kx
                glow_text(img, (sx, y), s, self.fk, acc, glow_px=glow_px, glow_a=ga, alpha=a * clamp((t - t0) / 0.15))
            else:  # rise: 92% -> 100% scale, fade, bloom
                q = ease_out_quart((t - t0) / 0.28)
                glow_text(img, (kx, y + (1 - q) * 18 * u * k), key, self.fk, acc, glow_px=glow_px, glow_a=ga, alpha=a * clamp((t - t0) / 0.18),
                          scale=lerp(0.92, 1.0, q))
        y += asc(self.fk) + lh(self.fk) * 0.1 + 8 * u * k
        if self.tl:
            right = p.get("tail_align") == "right"; i = 0
            for l in self.tl:
                ws = l.split(); lw_ = tw(self.fs, l); x = (ox + self.bw - lw_) if right else ((cx - lw_ / 2) if center else ox)
                for w in ws:
                    c = cs[2 + i] if 2 + i < len(cs) else cs[-1]; q = clamp((t - c) / 0.08)
                    text(img, (x, y), w, self.fs, fg, a * q); x += tw(self.fs, w + " "); i += 1
                y += lh(self.fs)


# ============================================================================ SP03 pill caption
class PillCaption(Component):
    """params: text with one [bracketed] word or phrase for the pill, e.g. "LET ME BE [CLEAR] WITH YOU" or
    "SELLING [AI WEBSITE] SYSTEMS"; upper (true); size (units); words_per_line (4, a pill counts as one);
    cues [one per word/pill, absolute source seconds]."""
    wants_panel = False
    width = (0.5, 0.8)
    def measure(self, maxw, maxh):
        p, u, k = self.p, self.u, self.k
        self.f = self.F("font_semibold", p.get("size", 52))
        raw = p.get("text", ""); raw = raw.upper() if p.get("upper", True) else raw
        self.words = [(w.strip("[]"), w.startswith("[")) for w in re.findall(r"\[[^\]]+\]|\S+", raw)]
        per = p.get("words_per_line", 4); self.lines = [self.words[i:i + per] for i in range(0, len(self.words), per)]
        self.px = 16 * u * k; self.sp = tw(self.f, " ")
        def lw_(ln): return sum(tw(self.f, w) + (2 * self.px if pill else 0) for w, pill in ln) + self.sp * (len(ln) - 1)
        self.bw = max(lw_(l) for l in self.lines); self.L = lh(self.f) * 1.25
        self.cue_list = self.cues(len(self.words), first=0.0, gap=0.2)
        if not p.get("cues"): self.cue_list = [0.18 * i for i in range(len(self.words))]
        self.settle_extra = 0.6
        return self.bw, self.L * len(self.lines)
    def draw(self, img, ox, oy, t, a):
        u, k = self.u, self.k; i = 0; fg, card, ink = self.col("text"), self.col("card"), self.col("ink")
        for li, ln in enumerate(self.lines):
            x = ox; y = oy + li * self.L
            for w, pill in ln:
                c = self.cue_list[i]; ww = tw(self.f, w)
                if pill:
                    q = ease_out_quart((t - c) / 0.2); full = ww + 2 * self.px
                    if q > 0:
                        rect(img, (x, y - 8 * u * k, x + full * q, y + asc(self.f) + 10 * u * k), card, (asc(self.f) + 18 * u * k) / 2, a)
                    text(img, (x + self.px, y), w, self.f, ink, a * clamp((t - c - 0.14) / 0.1)); x += full + self.sp
                else:
                    text(img, (x, y), w, self.f, fg, a * clamp((t - c) / 0.08)); x += ww + self.sp
                i += 1


# ============================================================================ SP04 polaroid board
class Polaroids(Component):
    """params: title ("such as"), items [{path, label, sub}], tilt (degrees, default 4), cues [one per item].
    Creator-supplied photos only. Full-screen: the board fills the frame."""
    wants_panel = False
    full_width = (0.8, 0.84)
    def measure(self, maxw, maxh):
        p, u, k = self.p, self.u, self.k; items = p.get("items", [])
        self.ft = self.F("font_regular", 40); self.fc = self.F("font_semibold", 22); self.fsub = self.F("font_regular", 20)
        self.cw = maxw * 0.52; self.b = 14 * u * k; self.bot = 64 * u * k
        self.cards = []
        for i, it in enumerate(items):
            im = Image.open(self.c.path(it["path"])).convert("RGBA")
            iw = int(self.cw - 2 * self.b); ih = int(iw * 0.72)
            s = max(iw / im.width, ih / im.height); im = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)
            l, t_ = (im.width - iw) // 2, (im.height - ih) // 2; im = im.crop((l, t_, l + iw, t_ + ih))
            card = Image.new("RGBA", (int(self.cw), int(ih + self.b + self.bot)), rgba("#F7F5EF"))
            card.alpha_composite(im, (int(self.b), int(self.b)))
            lab = it.get("label", "")
            if lab:
                cy = ih + self.b + 18 * u * k; lw = tw(self.fc, lab) + 24 * u * k
                d = Image.new("RGBA", card.size, (0, 0, 0, 0)); rect(d, (self.b, cy, self.b + lw, cy + lh(self.fc) + 8 * u * k), self.col("chip"), 8 * u * k)
                text(d, (self.b + 12 * u * k, cy + 4 * u * k), lab, self.fc, self.col("ink")); card.alpha_composite(d)
                sub = it.get("sub", "")
                if p.get("numbered", True): sub = f"{i + 1:02d}" + (f" \u00b7 {sub}" if sub else "")
                if sub: text(card, (self.b + lw + 14 * u * k, cy + 6 * u * k), sub, self.fsub, self.col("ink_muted"))
            deg = p.get("tilt", 4) * (-1 if i % 2 == 0 else 1) * (0.6 + 0.4 * ((i * 37) % 5) / 4)
            rc = card.rotate(deg, resample=Image.BICUBIC, expand=True); self.cards.append(rc)
            pad = int(30 * u * k); sh = Image.new("RGBA", (rc.width + 2 * pad, rc.height + 2 * pad), (0, 0, 0, 0))
            sh.paste((20, 16, 10, 150), (pad, pad), rc.getchannel("A")); self.shadows = getattr(self, "shadows", [])
            self.shadows.append((sh.filter(ImageFilter.GaussianBlur(12 * u * k)), pad))
        self.shadows = self.shadows[-len(self.cards):] if self.cards else []
        self.th = lh(self.ft) + 40 * u * k if p.get("title") else 0
        step = (self.cards[0].height * 0.88) if self.cards else 0
        self.step = step; self.mw = maxw
        h = self.th + (step * (len(self.cards) - 1) + (self.cards[-1].height if self.cards else 0))
        if h > maxh and self.cards: self.step = max(0, (maxh - self.th - self.cards[-1].height) / max(1, len(self.cards) - 1)); h = maxh
        self.cue_list = self.cues(len(self.cards), first=0.15, gap=0.5)
        self.settle_extra = 0.6
        return maxw, h
    def draw(self, img, ox, oy, t, a):
        p, u, k = self.p, self.u, self.k
        comp(img, paper_texture(img.width, img.height, self.T.get("paper", "#D9D2C5")), (0, 0), a)
        if p.get("title"): text(img, (ox + self.mw / 2, oy), p["title"], self.ft, self.col("ink"), a * clamp(t / 0.25), align="center")
        y0 = oy + self.th
        for i, card in enumerate(self.cards):
            c = self.cue_list[i]; q = clamp((t - c) / 0.36)
            if q <= 0: continue
            e = ease_out_cubic(q)
            x = ox + (0 if i % 2 == 0 else self.mw - card.width); y = y0 + i * self.step; x_, y_ = x, y
            im = card
            if e < 1:
                blur = (1 - e) * 22 * u * k; sc = lerp(1.14, 1.0, e)
                im = card.resize((max(1, int(card.width * sc)), max(1, int(card.height * sc))), Image.BILINEAR)
                if blur > 0.6: im = im.filter(ImageFilter.GaussianBlur(blur))
                x -= (im.width - card.width) / 2; y -= (im.height - card.height) / 2 - (1 - e) * 40 * u * k
            sh, pad = self.shadows[i]
            comp(img, sh, (x_ - pad + 8 * u, y_ - pad + 14 * u + (1 - e) * 40 * u * k), 0.55 * a * e)
            comp(img, im, (x, y), a * clamp(q * 1.6))


# ============================================================================ SP05 growth chart
class GrowthChart(Component):
    """params: eyebrow ("I've made"), points [{x, y}], value (final display, e.g. "$1,400,000"; default from last y),
    chips ["6 months", "12 months", "all time"], active (index), y_ticks [values] or auto, y_format ("$0.0M"),
    draw_time (s). The header counter always shows the value at the line's head, so it lands exactly on `value`."""
    wants_panel = False
    max_full = 940
    def measure(self, maxw, maxh):
        p, u, k = self.p, self.u, self.k; self.mw = maxw
        self.fe = self.F("font_regular", 34); self.fv = self.F("font_display", 118); self.fc = self.F("font_regular", 22); self.fa = self.F("font_regular", 22)
        pts = p.get("points", []); self.val = p.get("value") or (fmt_like("$0", pts[-1]["y"]) if pts else "")
        while tw(self.fv, self.val) > maxw and self.fv.size > 30: self.fv = font(self.T["font_display"], self.fv.size * 0.92)
        self.hh = lh(self.fe) + asc(self.fv) + lh(self.fv) * 0.15 + (lh(self.fc) + 30 * u * k if p.get("chips") else 0) + 40 * u * k
        self.ph = min(maxh - self.hh - lh(self.fa) - 30 * u * k, maxw * 0.95)
        self.cue_list = [0.25]; self.dt = p.get("draw_time", clamp(self.el.dur * 0.55, 1.2, 3.0)); self.settle_extra = self.dt + 0.6
        return maxw, self.hh + self.ph + lh(self.fa) + 20 * u * k
    def draw(self, img, ox, oy, t, a):
        p, u, k, W = self.p, self.u, self.k, self.mw; pts = p.get("points", []); fg, acc = self.col("text"), self.col("accent")
        y = oy; ga = a * clamp(t / 0.3)
        text(img, (ox, y), p.get("eyebrow", ""), self.fe, fg, ga); y += lh(self.fe)
        n = len(pts); q = ease_in_out((t - 0.25) / self.dt)
        ys = [pt["y"] for pt in pts] or [0]; y1 = max(p.get("y_max") or 0, max(ys) * 1.08) or 1; y0v = p.get("y_min", 0)
        # head position and value
        if n >= 2:
            fpos = q * (n - 1); i = min(n - 2, int(fpos)); f = fpos - i; hv = lerp(ys[i], ys[i + 1], f)
        else: hv = ys[0]
        shown = self.val if q >= 1 else fmt_like(self.val, hv)
        glow_text(img, (ox, y), shown, self.fv, mix(self.T["text"], self.T["accent"], 0.35), glow_px=12 * u * k, glow_a=0.45, alpha=ga)
        y += asc(self.fv) + lh(self.fv) * 0.15 + 18 * u * k
        if p.get("chips"):
            x = ox
            for ci, ch in enumerate(p["chips"]):
                cw = tw(self.fc, ch) + 30 * u * k; on = ci == p.get("active", 1); hh = lh(self.fc) + 12 * u * k
                if on: rect(img, (x, y, x + cw, y + hh), acc, hh / 2, ga)
                else: rect(img, (x, y, x + cw, y + hh), (0, 0, 0, 0), hh / 2, ga, outline=self.col("muted", 120), width=max(1, int(1.5 * u)))
                text(img, (x + 15 * u * k, y + 6 * u * k), ch, self.fc, self.col("ink") if on else fg, ga); x += cw + 12 * u * k
            y += lh(self.fc) + 30 * u * k
        y += 22 * u * k
        labw = 90 * u * k; x0, x1, top, bot = ox, ox + W - labw, y, y + self.ph
        ticks = p.get("y_ticks") or [y1 * i / 4 for i in range(5)]; fmt = p.get("y_format", "$auto")
        for v in ticks:
            yy = bot - (bot - top) * clamp((v - y0v) / (y1 - y0v))
            text(img, (ox + W, yy - asc(self.fa) / 2), fmt_axis(fmt, v) if not isinstance(v, str) else v, self.fa, self.col("muted"), ga, align="right")
        if n < 2: return
        P = [(x0 + (x1 - x0) * i / (n - 1), bot - (bot - top) * clamp((pt["y"] - y0v) / (y1 - y0v))) for i, pt in enumerate(pts)]
        for i, pt in enumerate(pts): text(img, (P[i][0], bot + 14 * u * k), str(pt["x"]), self.fa, self.col("muted"), ga, align="center")
        fpos = q * (n - 1); i = min(n - 2, int(fpos)); f = fpos - i
        drawn = P[:i + 1] + [(lerp(P[i][0], P[i + 1][0], f), lerp(P[i][1], P[i + 1][1], f))]
        if t < 0.25: return
        # area: accent fading to transparent toward the baseline
        lay = Image.new("RGBA", img.size, (0, 0, 0, 0)); m = Image.new("L", img.size, 0)
        ImageDraw.Draw(m).polygon(drawn + [(drawn[-1][0], bot), (drawn[0][0], bot)], fill=255)
        grad = Image.linear_gradient("L").resize((1, max(1, int(bot - top)))).transpose(Image.FLIP_TOP_BOTTOM)
        gfull = Image.new("L", img.size, 0); gfull.paste(grad.resize((img.width, max(1, int(bot - top)))), (0, int(top)))
        from PIL import ImageChops
        alpha = ImageChops.multiply(m, gfull.point(lambda v: int(v * 0.42)))
        lay.paste(Image.new("RGBA", img.size, acc), (0, 0), alpha); comp(img, lay, (0, 0), a)
        gl = Image.new("RGBA", img.size, (0, 0, 0, 0)); line(gl, drawn, acc, 10 * u * k)
        comp(img, gl.filter(ImageFilter.GaussianBlur(10 * u * k)), (0, 0), a * 0.5)
        line(img, drawn, mix(self.T["text"], self.T["accent"], 0.4), max(3, 4 * u * k), a)
        hx, hy = drawn[-1]; r = 9 * u * k
        g2 = Image.new("RGBA", img.size, (0, 0, 0, 0)); rect(g2, (hx - r * 2, hy - r * 2, hx + r * 2, hy + r * 2), fg, r * 2)
        comp(img, g2.filter(ImageFilter.GaussianBlur(8 * u * k)), (0, 0), a * 0.7)
        rect(img, (hx - r, hy - r, hx + r, hy + r), fg, r, a)


# ============================================================================ SP06 proof frame (simulated UI)
class ProofFrame(Component):
    """params: label ("cash collected"), frame [x0, y0, x1, y1] as fractions of the box, toast {title, line, amount},
    cues [frame, toast]. Simulated: illustrates a real, creator-confirmed figure; the EDL labels it."""
    wants_panel = False
    width = (0.5, 0.86)
    def measure(self, maxw, maxh):
        u, k = self.u, self.k
        self.fl = self.F("font_semibold", 22); self.ft = self.F("font_semibold", 18); self.fm = self.F("font_regular", 24); self.fa = self.F("font_display", 46)
        self.bw, self.bh = maxw, min(maxh, maxw * 1.3)
        self.cue_list = self.cues(2, first=0.1, gap=0.6); self.settle_extra = 0.8
        return self.bw, self.bh
    def draw(self, img, ox, oy, t, a):
        p, u, k = self.p, self.u, self.k; c0, c1 = self.cue_list
        fx = p.get("frame", [0.24, 0.08, 0.78, 0.58]); x0, y0, x1, y1 = ox + fx[0] * self.bw, oy + fx[1] * self.bh, ox + fx[2] * self.bw, oy + fx[3] * self.bh
        q = ease_out_quart((t - c0) / 0.25)
        if q > 0:
            s = lerp(1.05, 1.0, q); cx, cy = (x0 + x1) / 2, (y0 + y1) / 2; hw, hh = (x1 - x0) / 2 * s, (y1 - y0) / 2 * s
            rect(img, (cx - hw, cy - hh, cx + hw, cy + hh), (255, 255, 255, 34), 4 * u, a * q, outline=(255, 255, 255, 215), width=max(2, int(2 * u)))
            if p.get("label"):
                l = p["label"]; lw = tw(self.fl, l) + 20 * u * k; lh_ = lh(self.fl) + 8 * u * k
                rect(img, (cx - hw + 10 * u, cy - hh - lh_ / 2, cx - hw + 10 * u + lw, cy - hh + lh_ / 2), (250, 250, 248, 255), 6 * u, a * q)
                text(img, (cx - hw + 20 * u, cy - hh - lh_ / 2 + 4 * u * k), l, self.fl, rgba("#161A18"), a * q)
        tst = p.get("toast")
        if tst:
            q2 = ease_out_quart((t - c1) / 0.32)
            if q2 > 0:
                tw_ = self.bw * 0.86; th = 150 * u * k; tx = ox + (self.bw - tw_) / 2; ty = oy + self.bh - th - 20 * u * k + (1 - q2) * 50 * u * k
                shadow(img, (tx, ty, tx + tw_, ty + th), 22 * u * k, 20 * u, 0.45 * a * q2)
                rect(img, (tx, ty, tx + tw_, ty + th), (26, 31, 28, 232), 22 * u * k, a * q2)
                ic = 58 * u * k; ix, iy = tx + 24 * u * k, ty + (th - ic) / 2
                rect(img, (ix, iy, ix + ic, iy + ic), self.col("accent"), 14 * u * k, a * q2)
                text(img, (ix + ic / 2, iy + (ic - asc(self.fm)) / 2), "$", self.fm, self.col("ink"), a * q2, align="center")
                lx = ix + ic + 22 * u * k; yy = ty + 20 * u * k
                text(img, (lx, yy), tst.get("title", "").upper(), self.ft, self.col("muted"), a * q2); yy += lh(self.ft)
                text(img, (lx, yy), tst.get("line", ""), self.fm, self.col("text"), a * q2); yy += lh(self.fm)
                text(img, (lx, yy), tst.get("amount", ""), self.fa, mix(self.T["text"], self.T["accent"], 0.3), a * q2)


# ============================================================================ GS canvas (grid board with a window for the speaker card)
class CanvasFrame(Element):
    """Full-frame grid board drawn over the base video with a rounded, transparent window where the speaker card sits.
    Mode (light | dark) and the window follow ctx.canvas_mode_at / the base segments."""
    kind = "canvas"
    def __init__(self, ctx):
        super().__init__(ctx, 0.0, ctx.duration, 0, 0); self.idx = "canvas"
    def frame_key(self, t):
        s = self.c.seg_at(t); return (self.c.canvas_mode_at(t), tuple(int(v) for v in s["dest"]), s.get("kind"))
    def draw(self, img, t):
        c, u, T = self.c, self.u, self.T; W, H = img.size; mode = c.canvas_mode_at(t); s = c.seg_at(t)
        if s.get("kind") == "frame": return   # card switched off: the speaker fills the frame, no board over them
        bg = T["canvas_dark"] if mode == "dark" else T["canvas_light"]; gl = T["grid_dark"] if mode == "dark" else T["grid_light"]
        rect(img, (0, 0, W, H), rgba(bg))
        g = T.get("grid_size", 132) * u; lw = max(2, int(2 * u)); d = ImageDraw.Draw(img)
        x0 = (W / 2) % g; y0 = (H * 0.5) % g
        xs = [x0 + i * g for i in range(int(W / g) + 2)]; ys = [y0 + i * g for i in range(int(H / g) + 2)]
        for x in xs: d.line([(x, 0), (x, H)], fill=rgba(gl), width=lw)
        for y in ys: d.line([(0, y), (W, y)], fill=rgba(gl), width=lw)
        if mode != "dark":  # soft white fade at top and bottom
            fade = Image.linear_gradient("L").resize((W, int(H * 0.16)))
            top = Image.new("RGBA", fade.size, rgba(bg)); top.putalpha(fade.transpose(Image.FLIP_TOP_BOTTOM).point(lambda v: int(v * 0.9)))
            img.alpha_composite(top, (0, 0)); bot = Image.new("RGBA", fade.size, rgba(bg)); bot.putalpha(fade.point(lambda v: int(v * 0.9)))
            img.alpha_composite(bot, (0, H - fade.size[1]))
        if s.get("kind") not in ("card", "split"): return
        dx, dy, dw, dh = [v * SS for v in s["dest"]]; card = s.get("kind") == "card"
        r = T.get("card_radius", 30) * u if card else 0   # split screen: a square window on the speaker's half
        if card: shadow(img, (dx, dy + 10 * u, dx + dw, dy + dh + 10 * u), r, 26 * u, 0.30 if mode != "dark" else 0.6)
        hole = Image.new("L", (W, H), 255); ImageDraw.Draw(hole).rounded_rectangle((dx, dy, dx + dw, dy + dh), radius=int(r), fill=0)
        from PIL import ImageChops
        img.putalpha(ImageChops.multiply(img.getchannel("A"), hole))


COMPONENTS.update({"stat_caption": StatCaption, "pill_caption": PillCaption, "polaroids": Polaroids,
                   "growth_chart": GrowthChart, "proof_frame": ProofFrame})
SIMULATED.add("proof_frame")
