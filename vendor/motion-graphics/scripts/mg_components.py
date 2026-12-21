"""
mg_components.py - the Renom component library.

Every scene component is a class with:
  measure(maxw, maxh) -> (w, h)   content size in SS pixels (it may shrink itself to fit)
  draw(img, ox, oy, t, a)         draw at offset (ox, oy) for local time t (s since the graphic entered), global alpha a
It sizes itself with self.k (1.0 = full-screen scale; smaller for overlay / split) and reveals its parts on
cues: absolute *source* times taken from the transcript (mapped through cuts), or an even default stagger.

SceneElement wraps a component and handles the three layouts:
  overlay      card on top of the speaker, placed clear of the face and captions
  full_screen  opaque background, dissolves in/out; speaker audio continues
  split_screen speaker moved to one half by the base-video pass; graphic fills the other half
"""
import math, os, re
from PIL import Image, ImageDraw
from mg_core import *

# ============================================================================ elements (clips on the output timeline)
class Element:
    kind = "element"
    def __init__(self, ctx, start, dur, intro=None, outro=None):
        self.c, self.T = ctx, ctx.tk
        self.start, self.dur = float(start), float(dur)
        self.intro = float(self.T["intro"] if intro is None else intro)
        self.outro = float(self.T["outro"] if outro is None else outro)
        self.u = ctx.u * SS
        self.x = self.y = 0; self.w, self.h = ctx.W, ctx.H
        self.scene = None
        self.halo = None   # (colour, strength): set by the legibility pass when the text needs a backing
    def pin(self, t, d=0.0, dur=None, ease=ease_out_cubic):
        dur = self.intro if dur is None else dur
        return ease((t - d) / dur) if dur > 0 else (1.0 if t >= d else 0.0)
    def pout(self, t):
        if self.outro <= 0: return 1.0
        return 1 - ease_in_cubic((t - (self.dur - self.outro)) / self.outro)
    def settle(self):
        """Local time after which the clip holds still until its exit (None = always animating)."""
        return None
    def static_at(self, t):
        st = self.settle()
        return st is not None and st <= t < self.dur - self.outro - 1e-6
    def frame_key(self, t):
        """Equal keys on consecutive frames mean an identical image (lets the renderer reuse it)."""
        return "hold" if self.static_at(t) else None
    def local(self, src_t):  # absolute source time -> local time of this clip
        return self.c.tm.out(float(src_t)) - self.start
    def frame(self, t):
        img = Image.new("RGBA", (int(self.w) * SS, int(self.h) * SS), (0, 0, 0, 0))
        self.draw(img, t)
        h = self.halo_at(t)
        if h: img = add_halo(img, h[0], self.u, h[1])
        sh = self.shadow_at(t)
        if sh: img = add_shadow(img, self.u, sh)
        return img.reduce(SS) if SS > 1 else img
    def halo_at(self, t): return self.halo
    def shadow_at(self, t): return None
    def draw(self, img, t): raise NotImplementedError
    def box(self): return (self.x, self.y, self.x + self.w, self.y + self.h)


class Component:
    wants_panel = True
    max_full = None               # comfortable max content width on a full-screen card, in units (None = use full_width)
    width = (0.42, 0.86)          # overlay content width as a fraction of frame width (landscape, vertical)
    full_width = (0.78, 0.86)
    def __init__(self, p, ctx, el):
        self.p, self.c, self.el, self.T = p, ctx, el, ctx.tk
        self.u = ctx.u * SS; self.k = 1.0
    def F(self, key, size): return font(self.T.get(key, key), size * self.u * self.k)
    def col(self, key, a=None):
        v = self.T.get(key, key); c = rgba(v)
        return c if a is None else (*c[:3], a)
    def cues(self, n, first=None, gap=None):
        """Local reveal times for n parts: explicit p['cues'] (absolute source seconds) or an even stagger."""
        if self.p.get("cues"):
            cs = [max(0.0, self.el.local(x)) for x in self.p["cues"]][:n]
            while len(cs) < n: cs.append(cs[-1] + 0.4 if cs else 0.2)
            return cs
        first = self.el.intro * 0.5 if first is None else first
        avail = max(0.6, self.el.dur * 0.45)
        gap = gap if gap is not None else clamp(avail / max(1, n), 0.25, 0.8)
        return [first + i * gap for i in range(n)]
    def words_on_screen(self):
        out = []
        def walk(v):
            if isinstance(v, str): out.extend(v.split())
            elif isinstance(v, dict): [walk(x) for k, x in v.items() if k not in ("tone", "kind", "id", "from", "to", "path", "highlight")]
            elif isinstance(v, list): [walk(x) for x in v]
        walk({k: v for k, v in self.p.items() if k not in ("cues", "type", "position")}); return len(out)
    def last_cue(self):
        try: return max(self.cue_list) if getattr(self, "cue_list", None) else 0
        except ValueError: return 0
    def first_reveal(self):
        """Local time the first content appears (titles show at once)."""
        if self.p.get("title") or self.p.get("kicker") or self.p.get("baseline"): return 0.0
        return min(self.cue_list) if self.cue_list else 0.0
    def measure(self, maxw, maxh): raise NotImplementedError
    def draw(self, img, ox, oy, t, a): raise NotImplementedError


class SceneElement(Element):
    kind = "scene"
    def __init__(self, ctx, scene, comp_cls):
        a, b = ctx.tm.out(scene["start"]), ctx.tm.out(scene["end"])
        super().__init__(ctx, a, max(0.1, b - a), scene.get("intro"), scene.get("outro"))
        self.scene = scene; self.layout = scene.get("layout", "overlay")
        self.comp = comp_cls(dict(scene.get("params", {})), ctx, self)
        c, u = ctx, self.u
        surf = scene.get("surface") or (self.T.get("overlay_surface", "dark") if self.layout == "overlay" else "dark")
        if scene.get("background") in ("card", "light", "paper"): surf = "light"
        self.ST = surface_tokens(self.T, surf); self.comp.T = self.ST; self.surface = surf
        self.trans = scene.get("transition", self.T["transition"]); self.tt = float(self.T["transition_time"])
        if self.layout == "full_screen":
            self.comp.k = float(scene.get("scale", 1.0))
            L, T, R, B = c.safe_box()
            band = c.caption_band if (c.caption_band and scene.get("caption_behavior", "show") != "hide" and not scene.get("_captions_moved")) else None
            bottom = min(B, band[1] - 20 * c.u) if band else B
            fw = c.W * self.comp.full_width[1 if c.vertical else 0] * SS
            mh = (bottom - T) * SS
            def fwk(): return min(fw, self.comp.max_full * c.u * SS * self.comp.k) if self.comp.max_full else fw
            self.cw, self.ch = self.comp.measure(fwk(), mh)
            if "scale" not in scene: self._grow(lambda: fwk(), mh, 0.5)
            self.w, self.h, self.x, self.y = c.W, c.H, 0, 0
            self.ax, self.ay = (c.W * SS - self.cw) / 2, ((T + bottom) / 2) * SS - self.ch / 2
        elif self.layout == "split_screen":
            self.comp.k = float(scene.get("scale", 1.1 if c.vertical else 0.85))
            ax, ay, aw, ah = c.split_area(scene)
            band = c.caption_band if (c.caption_band and scene.get("caption_behavior", "show") != "hide" and not scene.get("_captions_moved")) else None
            pad = 60 * c.u
            if band and band[1] < ay + ah and band[3] > ay:  # keep the graphic above the captions
                cut = (ay + ah) - band[1] + 10 * c.u; ah_g = ah - cut
            else: ah_g = ah
            self.cw, self.ch = self.comp.measure((aw - pad * 2) * SS, (ah_g - pad * 2) * SS)
            if "scale" not in scene: self._grow(lambda: (aw - pad * 2) * SS, (ah_g - pad * 2) * SS, 0.6)
            self.x, self.y, self.w, self.h = ax, ay, aw, ah
            self.ax, self.ay = (aw * SS - self.cw) / 2, (ah_g * SS - self.ch) / 2
        else:  # overlay
            self.comp.k = float(scene.get("scale", 0.78 if not c.vertical else 1.0))
            fw = c.W * scene.get("width", self.comp.width[1 if c.vertical else 0]) * SS
            self.pad = (44 * self.u * self.comp.k) if self.comp.wants_panel else 0
            self.cw, self.ch = self.comp.measure(fw - self.pad * 2, c.H * 0.6 * SS)
            self.w = int((self.cw + self.pad * 2) / SS) + 2; self.h = int((self.ch + self.pad * 2) / SS) + 2
            self.x, self.y = c.place_overlay(self, scene.get("position", "auto"), scene.get("offset", (0, 0)))
            self.ax, self.ay = self.pad, self.pad
        self.comp.cue_list = getattr(self.comp, "cue_list", [])

    def settle(self):
        last = max(self.comp.cue_list) if self.comp.cue_list else 0.0
        extra = getattr(self.comp, "settle_extra", 1.6)
        return max(self.intro, self.tt if self.layout != "overlay" else 0) + 0.05 if not self.comp.cue_list else max(last + extra, self.intro + 0.1)

    def _grow(self, maxw_fn, maxh, fill):
        """Scale a sparse full/split composition up (max 1.5x) until it fills `fill` of the height or width runs out."""
        for _ in range(12):
            if self.ch >= fill * maxh or self.comp.k >= 1.5: break
            k0, size0 = self.comp.k, (self.cw, self.ch)
            self.comp.k = k0 * 1.07
            cw, ch = self.comp.measure(maxw_fn(), maxh)
            if ch > maxh * 0.92 or cw > maxw_fn() + 1 or (cw, ch) == size0:
                self.comp.k = k0; self.cw, self.ch = self.comp.measure(maxw_fn(), maxh); break
            self.cw, self.ch = cw, ch

    def draw(self, img, t):
        c, u = self.c, self.u
        out = self.pout(t) if self.trans != "cut" or self.layout == "overlay" else (1.0 if t < self.dur else 0)
        W, H = img.size
        if self.layout == "full_screen":
            bgp = self.pin(t, 0, self.tt, ease_in_out) if self.trans != "cut" else 1.0
            rect(img, (0, 0, W, H), self.col_bg(), 0, bgp * out)
            if self.scene.get("background") == "paper": comp(img, paper_texture(W, H, self.T.get("paper", "#D9D2C5")), (0, 0), bgp * out)
            self.comp.draw(img, self.ax, self.ay, t, out)
        elif self.layout == "split_screen":
            bgp = self.pin(t, 0, self.tt, ease_in_out)
            rect(img, (0, 0, W, H), self.col_bg(), 0, bgp * out)
            self.comp.draw(img, self.ax, self.ay, t, out)
        else:
            p = self.pin(t, 0, self.intro, ease_out_cubic)
            if self.comp.wants_panel:
                dy = (1 - p) * 16 * u
                shadow(img, (0, dy, W, H + dy), self.T["radius"] * u, 16 * u, self.T["shadow"] * p * out)
                rect(img, (0, dy, W, H + dy), self.col_panel(), self.T["radius"] * u, p * out)
            self.comp.draw(img, self.ax, self.ay, t, out)
    def retone(self, toks):
        self.ST = toks; self.comp.T = toks
    def make_room(self, m):
        """Grow a panel-less overlay's box by m px each side so a halo isn't clipped."""
        if self.layout != "overlay" or self.comp.wants_panel: return
        self.x -= m; self.y -= m; self.w += 2 * m; self.h += 2 * m; self.ax += m * SS; self.ay += m * SS
    def col_bg(self):
        b = self.scene.get("background")
        if b == "paper": return rgba(self.T.get("paper", "#D9D2C5"))
        return rgba(self.ST["bg"] if (not b or b in ("card", "light")) else self.T.get(b, b))
    def col_panel(self): return rgba(self.ST["panel"], int(self.ST["panel_alpha"]))
    def frame_key(self, t):
        if hasattr(self.comp, "frame_key"):
            k = self.comp.frame_key(t)
            if k is not None and self.pin(t, 0, self.intro) >= 1 and self.pout(t) >= 1: return k
        return super().frame_key(t)


# ============================================================================ kinetic typography
class KineticText(Component):
    max_full = 1500
    """Hooks, questions, key statements. params: text, kicker, emphasis[], underline(bool), align, size, max_lines,
    reveal('mask'|'word'|'pop'), cues[one per line]."""
    wants_panel = True
    width = (0.4, 0.86)
    def measure(self, maxw, maxh):
        p = self.p; size = p.get("size", self.T["headline_size"])
        ml = p.get("max_lines", 4 if self.c.vertical else 3)
        self.f, self.lines = fit_font(self.T["font_display"], size * self.u * self.k, p.get("text", ""), maxw, ml)
        while lh(self.f) * len(self.lines) * 1.05 > maxh * 0.9 and self.f.size > 20:
            self.f, self.lines = fit_font(self.T["font_display"], self.f.size * 0.9, p.get("text", ""), maxw, ml)
        self.kf = self.F("font_semibold", 30)
        self.kh = lh(self.kf) + 18 * self.u * self.k if p.get("kicker") else 0
        self.L = lh(self.f) * p.get("line_height", 1.04)
        self.bw = max(tw(self.f, l) for l in self.lines) if self.lines else 0
        if p.get("kicker"): self.bw = max(self.bw, tw(self.kf, p["kicker"].upper()))
        emph = {re.sub(r"[^\w%$]", "", w.lower()) for w in p.get("emphasis", [])}
        self.words = []
        for li, l in enumerate(self.lines):
            x = 0
            for w in l.split():
                self.words.append((li, x, w, re.sub(r"[^\w%$]", "", w.lower()) in emph)); x += tw(self.f, w + " ")
        self.cue_list = self.cues(len(self.lines), first=0.1 + (0.15 if p.get("kicker") else 0),
                                  gap=self.T["stagger"] * 2.2)
        return self.bw, self.kh + self.L * len(self.lines)

    def draw(self, img, ox, oy, t, a):
        p, u = self.p, self.u; align = p.get("align", "center"); mode = p.get("reveal", self.T["reveal"])
        if p.get("kicker"):
            kp = clamp(t / 0.4)
            masked(img, (ox + (self.bw / 2 if align == "center" else 0), oy), p["kicker"].upper(), self.kf, self.col("accent"), kp, a, align)
        wi = 0
        for li, l in enumerate(self.lines):
            lw = tw(self.f, l); lx = ox + ((self.bw - lw) / 2 if align == "center" else 0); y = oy + self.kh + li * self.L
            tl = self.cue_list[li]
            for (wl, x, w, em) in [x for x in self.words if x[0] == li]:
                col = self.col("accent") if em else self.col(p.get("color", "text"))
                if mode == "pop":
                    q = (t - tl - wi * self.T["stagger"] * 0.6) / 0.35
                    if q > 0: text(img, (lx + x, y + (1 - ease_out_cubic(q)) * 14 * u), w, self.f, col, clamp(q * 2.5) * a,
                                   scale=lerp(0.7, 1, ease_out_back(q)), stroke=int(p.get("stroke", 0) * u))
                else:
                    d = (wi - sum(1 for z in self.words if z[0] < li)) * self.T["stagger"] * 0.5 if mode == "word" else 0
                    q = (t - tl - d) / (self.T["intro"] + (0.15 if mode != "scale" else 0.0))
                    reveal(img, (lx + x, y), w, self.f, col, clamp(q), a, mode="scale" if mode == "scale" else ("fade" if mode == "fade" else "mask"),
                           stroke=int(p.get("stroke", 0) * u))
                if em and p.get("underline", True) and mode != "pop":
                    q2 = clamp((t - tl - 0.35) / 0.4)
                    if q2 > 0:
                        uw = tw(self.f, w.rstrip(".,!?:;")) * ease_out_expo(q2)
                        yy = y + asc(self.f) + 10 * u * self.k
                        rect(img, (lx + x, yy, lx + x + uw, yy + max(3, 7 * u * self.k)), self.col("accent"), 0, a)
                wi += 1


# ============================================================================ numbers
def fmt_like(template, value):
    """Format value with the prefix/suffix/decimals/commas of template, e.g. '$1,000,000' + 700000 -> '$700,000'."""
    m = re.match(r"^(.*?)(-?[\d,]*\.?\d+)(.*)$", template or "")
    if not m: return f"{value:,.0f}"
    pre, num, suf = m.groups(); dec = len(num.split(".")[1]) if "." in num else 0
    s = f"{value:,.{dec}f}" if ("," in num or abs(value) >= 10000) else f"{value:.{dec}f}"
    return pre + s + suf


class Counter(Component):
    max_full = 1100
    """Animated number. params: value ('$1.5B'), label, sublabel, count(true), count_time, disclosure, align."""
    width = (0.36, 0.8)
    def measure(self, maxw, maxh):
        p = self.p; v = p.get("value", "")
        self.fv = self.F("font_display", p.get("size", 170))
        while tw(self.fv, v) > maxw and self.fv.size > 30: self.fv = font(self.T["font_display"], self.fv.size * 0.9)
        self.fl = self.F("font_semibold", 40); self.fs = self.F("font_regular", 30)
        self.ll = wrap(self.fl, p.get("label", ""), maxw) if p.get("label") else []
        self.sl = wrap(self.fs, p.get("sublabel", ""), maxw) if p.get("sublabel") else []
        self.dl = wrap(self.fs, p.get("disclosure", ""), maxw) if p.get("disclosure") else []
        self.m = re.match(r"^(.*?)(-?[\d,]*\.?\d+)(.*)$", v)
        g = 26 * self.u * self.k
        self.bw = max([tw(self.fv, v)] + [tw(self.fl, l) for l in self.ll] + [tw(self.fs, l) for l in self.sl + self.dl])
        self.h = asc(self.fv) + g * 1.6 + lh(self.fl) * len(self.ll) + (g * 0.5 + lh(self.fs) * len(self.sl) if self.sl else 0) \
            + (g * 1.2 + lh(self.fs) * len(self.dl) if self.dl else 0) + lh(self.fv) * 0.12
        self.cue_list = self.cues(3, first=0.05, gap=0.35)
        self.settle_extra = max(1.6, p.get("count_time", 1.2) + 0.4)
        return self.bw, self.h

    def value_at(self, q):
        v = self.p.get("value", "")
        if not self.m or not self.p.get("count", True): return v
        num = float(self.m.group(2).replace(",", ""))
        return fmt_like(v, num * ease_out_expo(q)) if q < 1 else v

    def draw(self, img, ox, oy, t, a):
        p, u, k = self.p, self.u, self.k; cx = ox + self.bw / 2; c0, c1, c2 = self.cue_list
        q = clamp((t - c0) / p.get("count_time", 1.2))
        masked(img, (cx, oy), self.value_at(q), self.fv, self.col("text"), clamp((t - c0) / 0.5), a, "center", rise=0.5)
        y = oy + asc(self.fv) + lh(self.fv) * 0.12 + 18 * u * k
        rw = 110 * u * k * ease_out_expo((t - c1) / 0.5)
        rect(img, (cx - rw / 2, y, cx + rw / 2, y + 6 * u * k), self.col("accent"), 0, a)
        y += 26 * u * k * 1.6 - 18 * u * k
        for l in self.ll:
            masked(img, (cx, y), l, self.fl, self.col("text"), clamp((t - c1) / 0.5), a, "center"); y += lh(self.fl)
        if self.sl:
            y += 13 * u * k
            for l in self.sl: masked(img, (cx, y), l, self.fs, self.col("muted"), clamp((t - c2) / 0.5), a, "center"); y += lh(self.fs)
        if self.dl:
            y += 31 * u * k
            for l in self.dl: text(img, (cx, y), l, self.fs, mix(self.T["muted"], self.T["text"], 0.45), a * clamp((t - c2) / 0.4), align="center"); y += lh(self.fs)


class NumberDecomposition(Component):
    max_full = 1000
    """Total -> components -> remainder. params:
    total {label, display:'$1,000,000', amount:1000000}
    parts [{label, amount|null, display?, tone:'negative'|'neutral'}]
    result {label, display?, note?}     result amount is computed when every part has an amount
    disclosure (required when any amount is hypothetical), cues [total, parts..., result, disclosure]"""
    width = (0.46, 0.86)
    def measure(self, maxw, maxh):
        p, u = self.p, self.u; self.maxw = maxw
        tot = p.get("total", {}); parts = p.get("parts", []); res = p.get("result", {})
        self.numeric = isinstance(tot.get("amount"), (int, float)) and parts and all(isinstance(x.get("amount"), (int, float)) for x in parts)
        self.fl = self.F("font_semibold", 34); self.fv = self.F("font_display", 150)
        while tw(self.fv, tot.get("display", "")) > maxw and self.fv.size > 30: self.fv = font(self.T["font_display"], self.fv.size * 0.9)
        self.fr = self.F("font_semibold", 40); self.frv = self.F("font_bold", 40); self.fs = self.F("font_regular", 32)
        self.rows = []
        for x in parts:
            disp = x.get("display") or (fmt_like(tot.get("display", ""), x["amount"]) if self.numeric else "Varies")
            self.rows.append(("−", x.get("label", ""), disp, x.get("tone", "negative")))
        if self.numeric:
            self.remainder = tot["amount"] - sum(x["amount"] for x in parts)
            rdisp = res.get("display") or fmt_like(tot.get("display", ""), self.remainder)
        else:
            self.remainder = None; rdisp = res.get("display") or "Depends on your situation"
        self.result = ("=", res.get("label", "Remaining"), rdisp, "accent")
        # a row's label and value share one line: shrink both until the longest row fits with a clear gap
        def row_w(r): return 44 * u * self.k + tw(self.fr, r[1]) + 36 * u + tw(self.frv, r[2])
        while any(row_w(r) > maxw for r in self.rows + [self.result]) and self.fr.size > 22:
            self.fr = font(self.T.get("font_semibold", "font_semibold"), self.fr.size * 0.92); self.frv = font(self.T.get("font_bold", "font_bold"), self.frv.size * 0.92)
        self.dl = wrap(self.fs, p.get("disclosure", ""), maxw) if p.get("disclosure") else []
        self.notes = wrap(self.fs, res.get("note", ""), maxw) if res.get("note") else []
        k = self.k; self.g = 30 * u * k; self.rowh = lh(self.fr) + 26 * u * k; self.barh = 22 * u * k if self.numeric else 0
        self.h = lh(self.fl) + asc(self.fv) + lh(self.fv) * 0.1 + self.g + (self.barh + self.g * 1.4 if self.numeric else 0) \
            + self.rowh * (len(self.rows) + 1) + 14 * u * k + (lh(self.fs) * len(self.notes) + 8 * u * k if self.notes else 0) \
            + (self.g + lh(self.fs) * len(self.dl) if self.dl else 0)
        n = 2 + len(self.rows) + 1
        self.cue_list = self.cues(n, first=0.05)
        return maxw, self.h

    def draw(self, img, ox, oy, t, a):
        p, u, k, W = self.p, self.u, self.k, self.maxw; tot = p.get("total", {}); cs = self.cue_list
        masked(img, (ox, oy), tot.get("label", "").upper(), self.fl, self.col("muted"), clamp((t - cs[0]) / 0.45), a)
        y = oy + lh(self.fl)
        masked(img, (ox, y), tot.get("display", ""), self.fv, self.col("text"), clamp((t - cs[0] - 0.1) / 0.55), a, rise=0.6)
        y += asc(self.fv) + lh(self.fv) * 0.1 + self.g
        if self.numeric:
            q = ease_out_expo((t - cs[1]) / 0.7); bh = self.barh
            rect(img, (ox, y, ox + W * q, y + bh), self.col("neutral"), bh / 2, a)
            x_end = ox + W
            for i, part in enumerate(p.get("parts", [])):
                qi = ease_out_expo((t - cs[2 + i]) / 0.6)
                seg = W * part["amount"] / tot["amount"]
                tone = self.col("negative" if part.get("tone", "negative") == "negative" else "neutral")
                rect(img, (x_end - seg * qi, y, x_end, y + bh), tone, bh / 2, a * clamp(qi * 2))
                x_end -= seg
            qr = ease_out_expo((t - cs[-1]) / 0.6)
            rect(img, (ox, y, ox + (x_end - ox) * qr, y + bh), self.col("accent"), bh / 2, a * clamp(qr * 2))
            y += bh + self.g * 1.4
        for i, row in enumerate(self.rows + [self.result]):
            ci = cs[2 + i] if i < len(self.rows) else cs[-1]
            q = clamp((t - ci) / 0.5)
            if row[0] == "=":
                rect(img, (ox, y - 10 * u * k, ox + W * ease_out_expo(q), y - 10 * u * k + 3 * u * k), self.col("muted", 120), 0, a)
                y += 14 * u * k
            sym_col = self.col("negative") if row[3] == "negative" else (self.col("accent") if row[3] == "accent" else self.col("muted"))
            yy = y + (self.rowh - lh(self.fr)) / 2
            masked(img, (ox, yy), row[0], self.fr, sym_col, q, a)
            masked(img, (ox + 44 * u * k, yy), row[1], self.fr, self.col("text"), q, a)
            vcol = self.col("accent") if row[0] == "=" else (self.col("text") if self.numeric else self.col("muted"))
            masked(img, (ox + W, yy), row[2], self.frv, vcol, clamp((t - ci - 0.12) / 0.5), a, "right")
            y += self.rowh
        for l in self.notes:
            text(img, (ox + 44 * u * k, y), l, self.fs, self.col("muted"), a * clamp((t - cs[-1] - 0.3) / 0.4)); y += lh(self.fs)
        if self.dl:
            y += self.g
            dc = cs[2] if (self.numeric and len(cs) > 2) else cs[0]   # disclosure is up whenever an illustrative figure is
            for l in self.dl: text(img, (ox, y), l, self.fs, mix(self.T["muted"], self.T["text"], 0.45), a * clamp((t - dc) / 0.4)); y += lh(self.fs)


# ============================================================================ comparison & charts
class Comparison(Component):
    """Side-by-side. params: baseline, left{title, value, points[]}, right{...}, highlight('left'|'right'),
    highlight_label, difference, cues [baseline, left, right, difference]."""
    width = (0.6, 0.9)
    full_width = (0.82, 0.88)
    def measure(self, maxw, maxh):
        p, u, k = self.p, self.u, self.k; self.maxw = maxw
        self.stack = self.c.vertical and maxw < 900 * self.u
        self.fb = self.F("font_semibold", 40); self.ft = self.F("font_semibold", 46); self.fv = self.F("font_display", 110)
        self.fp = self.F("font_regular", 38); self.fd = self.F("font_bold", 44)
        self.gap = 34 * u * k; self.cp = 36 * u * k
        self.colw = maxw if self.stack else (maxw - self.gap) / 2
        iw = self.colw - self.cp * 2
        self.cols = []
        for side in ("left", "right"):
            s = p.get(side, {}); tl = wrap(self.ft, s.get("title", ""), iw)
            fv = self.fv
            while s.get("value") and tw(fv, s["value"]) > iw and fv.size > 24: fv = font(self.T["font_display"], fv.size * 0.9)
            pts = [wrap(self.fp, x, iw - 28 * u * k) for x in s.get("points", [])]
            h = self.cp * 2 + lh(self.ft) * len(tl) + (asc(fv) + 30 * u * k if s.get("value") else 0) + 14 * u * k \
                + sum(len(x) * lh(self.fp) + 10 * u * k for x in pts)
            self.cols.append({"s": s, "tl": tl, "fv": fv, "pts": pts, "h": h})
        self.colh = max(c["h"] for c in self.cols)
        self.bl = wrap(self.fb, p.get("baseline", ""), maxw) if p.get("baseline") else []
        self.dl = wrap(self.fd, p.get("difference", ""), maxw) if p.get("difference") else []
        bh = lh(self.fb) * len(self.bl) + (28 * u * k if self.bl else 0)
        dh = (30 * u * k + lh(self.fd) * len(self.dl)) if self.dl else 0
        body = self.colh * 2 + self.gap if self.stack else self.colh
        self.cue_list = self.cues(4, first=0.05)
        return maxw, bh + body + dh

    def draw(self, img, ox, oy, t, a):
        p, u, k, W = self.p, self.u, self.k, self.maxw; cs = self.cue_list; y = oy
        for l in self.bl:
            masked(img, (ox + W / 2, y), l, self.fb, self.col("muted"), clamp((t - cs[0]) / 0.45), a, "center"); y += lh(self.fb)
        if self.bl: y += 28 * u * k
        for i, col in enumerate(self.cols):
            side = ("left", "right")[i]; q = clamp((t - cs[1 + i]) / 0.5)
            x0 = ox if (self.stack or i == 0) else ox + self.colw + self.gap
            y0 = y + (i * (self.colh + self.gap) if self.stack else 0)
            if q <= 0: continue
            dy = (1 - ease_out_cubic(q)) * 20 * u
            hl = p.get("highlight") == side and t >= cs[3]
            rect(img, (x0, y0 + dy, x0 + self.colw, y0 + self.colh + dy), (mix(self.T["panel"], self.T["text"], 0.07) if self.T.get("_surface") == "light" else mix(self.T["panel"], "#FFFFFF", 0.06)), self.T["radius"] * u, a * q)
            if hl:
                hq = clamp((t - cs[3]) / 0.4)
                rect(img, (x0, y0 + dy, x0 + self.colw, y0 + self.colh + dy), (0, 0, 0, 0), self.T["radius"] * u, a * hq,
                     outline=self.col("accent"), width=max(2, 4 * u * k))
                if p.get("highlight_label"):
                    hf = self.F("font_bold", 24); lab = p["highlight_label"].upper()
                    bw = tw(hf, lab) + 28 * u * k; bh = lh(hf) + 12 * u * k
                    rect(img, (x0 + self.colw - bw - 18 * u * k, y0 + dy - bh / 2, x0 + self.colw - 18 * u * k, y0 + dy + bh / 2), self.col("accent"), bh / 2, a * hq)
                    text(img, (x0 + self.colw - bw / 2 - 18 * u * k, y0 + dy - bh / 2 + 6 * u * k), lab, hf, self.col("bg"), a * hq, align="center")
            yy = y0 + dy + self.cp; xx = x0 + self.cp
            for l in col["tl"]: masked(img, (xx, yy), l, self.ft, self.col("text"), q, a); yy += lh(self.ft)
            if col["s"].get("value"):
                yy += 14 * u * k
                masked(img, (xx, yy), col["s"]["value"], col["fv"], self.col("accent") if hl else self.col("text"), clamp((t - cs[1 + i] - 0.1) / 0.5), a)
                yy += asc(col["fv"]) + 16 * u * k
            yy += 14 * u * k
            for j, pl in enumerate(col["pts"]):
                qj = clamp((t - cs[1 + i] - 0.2 - j * 0.12) / 0.45)
                rect(img, (xx, yy + asc(self.fp) * 0.42, xx + 12 * u * k, yy + asc(self.fp) * 0.42 + 4 * u * k), self.col("muted"), 0, a * qj)
                for l in pl: masked(img, (xx + 28 * u * k, yy), l, self.fp, self.col("muted"), qj, a); yy += lh(self.fp)
                yy += 10 * u * k
        y += (self.colh * 2 + self.gap) if self.stack else self.colh
        if self.dl:
            y += 30 * u * k
            for l in self.dl: masked(img, (ox + W / 2, y), l, self.fd, self.col("accent"), clamp((t - cs[3]) / 0.5), a, "center"); y += lh(self.fd)


def nice_max(v, ticks=4):
    """Smallest round axis max >= v whose tick step (max/ticks) is a 1-2-2.5-5 number."""
    if v <= 0: return 1
    raw = v / ticks; e = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        if m * e >= raw - 1e-9: return m * e * ticks


class BarChart(Component):
    """Bars from a zero baseline. params: title, data[{label, value, display?, highlight?}], value_format ('$#,###M'
    style template, e.g. '$0.0M' or '0%'), orientation('auto'|'vertical'|'horizontal'), source_note, cues[per bar]."""
    width = (0.5, 0.88)
    def measure(self, maxw, maxh):
        p, u, k = self.p, self.u, self.k; self.maxw = maxw
        d = p.get("data", []); n = max(1, len(d))
        self.horiz = p.get("orientation", "auto") == "horizontal" or (p.get("orientation", "auto") == "auto" and (self.c.vertical or n > 6 or any(len(x.get("label", "")) > 14 for x in d)))
        self.ft = self.F("font_semibold", 40); self.fl = self.F("font_regular", 30); self.fv = self.F("font_bold", 32); self.fs = self.F("font_regular", 24)
        self.tl = wrap(self.ft, p.get("title", ""), maxw) if p.get("title") else []
        values = [x["value"] for x in d] + [0]
        self.low, self.high = min(values), max(values)
        self.span = self.high - self.low or 1
        self.disp = [x.get("display") or fmt_like(p.get("value_format", "0"), x["value"]) for x in d]
        unit = u * k
        self.notes = wrap(self.fs, p["source_note"], maxw) if p.get("source_note") else []
        th = lh(self.ft) * len(self.tl) + (30 * unit if self.tl else 0)
        sh = 24 * unit + lh(self.fs) * len(self.notes) if self.notes else 0
        # Measure once so changing values never push labels around during a reveal.
        def fitted(face, strings, width):
            longest = max((tw(face, v) for v in strings), default=0)
            return face if longest <= width else font(face.path, int(face.size * width / longest))

        self.fv = fitted(self.fv, self.disp, maxw * (0.42 if self.horiz else 0.92 / n))
        labels = [x.get("label", "") for x in d]
        if self.horiz:
            label_w = maxw - max((tw(self.fv, v) for v in self.disp), default=0) - 24 * unit
            self.fl = fitted(self.fl, labels, max(1, label_w))
            self.rowh = max(lh(self.fl), lh(self.fv)) + 48 * unit
            ch = self.rowh * n
        else:
            slot = maxw / n
            self.lbl = [wrap(self.fl, label, slot * 0.9) for label in labels]
            self.fl = fitted(self.fl, [l for lines in self.lbl for l in lines], slot * 0.9)
            self.label_h = lh(self.fl) * max(map(len, self.lbl), default=0) + 20 * unit
            self.value_h = lh(self.fv) + 10 * unit
            self.plot_h = max(1, min(maxh - th - sh - self.label_h - self.value_h, 520 * unit))
            ch = self.plot_h + self.label_h + self.value_h
        self.ch, self.th = ch, th
        self.cue_list = self.cues(n, first=0.25, gap=clamp(self.el.dur * 0.35 / n, 0.15, 0.6))
        return maxw, th + ch + sh

    def draw(self, img, ox, oy, t, a):
        data, unit, width = self.p.get("data", []), self.u * self.k, self.maxw
        for j, title in enumerate(self.tl):
            masked(img, (ox, oy + j * lh(self.ft)), title, self.ft, self.col("text"), clamp(t / 0.45), a)
        y = oy + self.th
        if not self.horiz:
            bottom = y + self.value_h + self.plot_h
            zero = bottom + self.plot_h * self.low / self.span
            slot = width / max(1, len(data))
            line(img, [(ox, zero), (ox + width * ease_out_cubic(t / 0.5), zero)],
                 self.col("muted", 160), max(2, 2 * unit), a)

        for i, x in enumerate(data):
            elapsed = t - self.cue_list[i]
            if elapsed < 0:
                continue
            progress = ease_out_cubic(elapsed / 0.72)
            reveal = a * ease_out_cubic(elapsed / 0.32)
            value_alpha = a * clamp((elapsed - 0.36) / 0.3)
            highlight = x.get("highlight")
            fill = self.col("accent" if highlight else "neutral")
            ink = self.col("text" if highlight else "muted")
            fraction = x["value"] / self.span
            if self.horiz:
                row = y + i * self.rowh
                text(img, (ox, row + asc(self.fv) - asc(self.fl)), x.get("label", ""), self.fl, ink, reveal)
                text(img, (ox + width, row), self.disp[i], self.fv, self.col("text"), value_alpha, align="right")
                top = row + self.rowh - 38 * unit
                bottom = top + 16 * unit
                zero = ox - width * self.low / self.span
                end = zero + width * fraction * progress
                rect(img, (ox, top, ox + width, bottom), self.col("muted", 48), 4 * unit, reveal)
                rect(img, (min(zero, end), top, max(zero, end), bottom), fill, 4 * unit, a)
                if self.low < 0:
                    line(img, [(zero, top - 4 * unit), (zero, bottom + 4 * unit)], ink, 2 * unit, reveal)
            else:
                cx = ox + slot * (i + 0.5)
                end = zero - self.plot_h * fraction * progress
                rect(img, (cx - slot * 0.29, min(zero, end), cx + slot * 0.29, max(zero, end)),
                     fill, 6 * unit, a)
                # Negative bars descend. Keep their figures above zero, clear of category labels.
                ty = zero - self.plot_h * max(0, fraction) - self.value_h
                text(img, (cx, ty), self.disp[i], self.fv, self.col("text"), value_alpha, align="center")
                for j, label in enumerate(self.lbl[i]):
                    text(img, (cx, bottom + 16 * unit + j * lh(self.fl)), label, self.fl, ink, reveal, align="center")
        for j, note in enumerate(self.notes):
            text(img, (ox, y + self.ch + 24 * unit + j * lh(self.fs)), note, self.fs,
                 self.col("muted"), a * clamp((t - 0.6) / 0.4))


class LineChart(Component):
    """Line drawn along labeled axes. params: title, points[{x, y}], y_format ('$0K'), y_min (0), y_max, area(true),
    annotate_last(true), annotations[{index, text}], source_note, draw_time (s)."""
    width = (0.5, 0.88)
    def measure(self, maxw, maxh):
        p, u, k = self.p, self.u, self.k; self.maxw = maxw
        self.ft = self.F("font_semibold", 40); self.fa = self.F("font_regular", 26); self.fv = self.F("font_bold", 34); self.fs = self.F("font_regular", 24)
        self.tl = wrap(self.ft, p.get("title", ""), maxw) if p.get("title") else []
        ys = [q["y"] for q in p.get("points", [])] or [0]
        self.y0 = p.get("y_min", 0); self.y1 = p.get("y_max") or nice_max(max(ys) * 1.05)
        self.th = lh(self.ft) * len(self.tl) + (30 * u * k if self.tl else 0)
        self.ph = min(maxh - self.th - lh(self.fa) * 2 - 40 * u * k, 560 * u * k, maxw * 0.62)
        self.cue_list = [0.3]
        self.settle_extra = p.get("draw_time", clamp(self.el.dur * 0.45, 1.0, 3.5)) + 1.0
        return maxw, self.th + self.ph + lh(self.fa) + 20 * u * k + ((20 * u * k + lh(self.fs)) if p.get("source_note") else 0)

    def draw(self, img, ox, oy, t, a):
        p, u, k, W = self.p, self.u, self.k, self.maxw; pts = p.get("points", []); y = oy
        for l in self.tl: masked(img, (ox, y), l, self.ft, self.col("text"), clamp(t / 0.45), a); y += lh(self.ft)
        y += 30 * u * k if self.tl else 0
        fmt = p.get("y_format", "0")
        labw = max(tw(self.fa, fmt_like(fmt, self.y1)), tw(self.fa, fmt_like(fmt, self.y0))) + 18 * u * k
        x0, x1, top, bot = ox + labw, ox + W - 30 * u * k, y, y + self.ph
        ga = a * clamp(t / 0.4)
        for i in range(5):
            v = self.y0 + (self.y1 - self.y0) * i / 4; yy = bot - (bot - top) * i / 4
            line(img, [(x0, yy), (x1, yy)], self.col("muted", 110 if i == 0 else 45), max(1, 2 * u * k if i == 0 else 1.2 * u * k), ga)
            text(img, (x0 - 14 * u * k, yy - asc(self.fa) / 2), fmt_like(fmt, v), self.fa, self.col("muted"), ga, align="right")
        n = len(pts)
        if n < 2: return
        P = [(x0 + (x1 - x0) * i / (n - 1), bot - (bot - top) * clamp((q["y"] - self.y0) / (self.y1 - self.y0))) for i, q in enumerate(pts)]
        step = max(1, math.ceil(n / 7))
        for i, q in enumerate(pts):
            if i % step == 0 or i == n - 1:
                text(img, (P[i][0], bot + 16 * u * k), str(q["x"]), self.fa, self.col("muted"), ga, align="center")
        dt = p.get("draw_time", clamp(self.el.dur * 0.45, 1.0, 3.5)); q = ease_in_out((t - 0.3) / dt)
        seg = [math.dist(P[i], P[i + 1]) for i in range(n - 1)]; L = sum(seg) * q; acc = 0; drawn = [P[0]]
        for i, s in enumerate(seg):
            if acc + s <= L: drawn.append(P[i + 1]); acc += s
            else:
                f = (L - acc) / s if s else 0; drawn.append((lerp(P[i][0], P[i + 1][0], f), lerp(P[i][1], P[i + 1][1], f))); break
        if p.get("area", True) and len(drawn) > 1:
            lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
            ImageDraw.Draw(lay).polygon(drawn + [(drawn[-1][0], bot), (drawn[0][0], bot)], fill=self.col("accent", 46))
            comp(img, lay, (0, 0), a)
        line(img, drawn, self.col("accent"), max(3, 6 * u * k), a)
        hx, hy = drawn[-1]; r = 9 * u * k
        rect(img, (hx - r, hy - r, hx + r, hy + r), self.col("accent"), r, a)
        for an in p.get("annotations", []):
            i = an["index"]
            if q >= i / (n - 1) - 1e-6:
                text(img, (P[i][0], P[i][1] - 50 * u * k), an["text"], self.fa, self.col("text"), a * clamp((q - i / (n - 1)) * 6), align="center")
        if p.get("annotate_last", True) and q >= 1:
            v = pts[-1].get("display") or fmt_like(fmt, pts[-1]["y"])
            text(img, (hx - 12 * u * k, hy - 60 * u * k), v, self.fv, self.col("text"), a * clamp((t - 0.3 - dt) / 0.3), align="right")
        if p.get("source_note"):
            text(img, (ox, bot + lh(self.fa) + 36 * u * k), p["source_note"], self.fs, self.col("muted"), ga)


# ============================================================================ structure
class Timeline(Component):
    """Milestones in order. params: title, items[{label, detail}], orientation('auto'), cues[per item]."""
    width = (0.5, 0.88)
    full_width = (0.86, 0.86)
    def measure(self, maxw, maxh):
        p, u, k = self.p, self.u, self.k; self.maxw = maxw; it = p.get("items", []); n = max(1, len(it))
        self.ft = self.F("font_semibold", 40); self.fl = self.F("font_bold", 36); self.fd = self.F("font_regular", 28)
        self.tl = wrap(self.ft, p.get("title", ""), maxw) if p.get("title") else []
        self.vert = p.get("orientation", "auto") == "vertical" or (p.get("orientation", "auto") == "auto" and (maxw < 1100 * self.u or n > 5))
        th = lh(self.ft) * len(self.tl) + (36 * u * k if self.tl else 0); self.th = th
        if self.vert:
            iw = maxw - 70 * u * k
            self.txt = [(wrap(self.fl, x.get("label", ""), iw), wrap(self.fd, x.get("detail", ""), iw)) for x in it]
            self.rows = [lh(self.fl) * len(a_) + lh(self.fd) * len(b_) + 34 * u * k for a_, b_ in self.txt]
            h = th + sum(self.rows)
        else:
            sw = maxw / n * 0.9
            self.txt = [(wrap(self.fl, x.get("label", ""), sw), wrap(self.fd, x.get("detail", ""), sw)) for x in it]
            h = th + 30 * u * k + 40 * u * k + max(lh(self.fl) * len(a_) + lh(self.fd) * len(b_) + 10 * u * k for a_, b_ in self.txt)
        self.cue_list = self.cues(n, first=0.3)
        return maxw, h

    def draw(self, img, ox, oy, t, a):
        p, u, k, W = self.p, self.u, self.k, self.maxw; cs = self.cue_list; n = len(self.txt); y = oy
        for l in self.tl: masked(img, (ox, y), l, self.ft, self.col("text"), clamp(t / 0.45), a); y += lh(self.ft)
        y += 36 * u * k if self.tl else 0
        r = 13 * u * k; lw = max(2, 4 * u * k)
        revealed = [ease_out_expo((t - c) / 0.5) for c in cs]
        if self.vert:
            lx = ox + 20 * u * k; ys, yy = [], y
            for i in range(n): ys.append(yy + asc(self.fl) / 2); yy += self.rows[i]
            line(img, [(lx, ys[0]), (lx, ys[-1])], self.col("neutral"), lw, a * clamp(t / 0.3))
            last = max([i for i in range(n) if t >= cs[i]] + [-1])
            if last > 0:
                prog = ys[last - 1] + (ys[last] - ys[last - 1]) * ease_out_expo((t - cs[last]) / 0.5)
                line(img, [(lx, ys[0]), (lx, prog)], self.col("accent"), lw, a)
            for i, (la, de) in enumerate(self.txt):
                q = revealed[i]
                rect(img, (lx - r, ys[i] - r, lx + r, ys[i] + r), self.col("accent") if q > 0 else self.col("neutral"), r, a)
                tx = lx + 50 * u * k; ty = ys[i] - asc(self.fl) / 2
                for l in la: masked(img, (tx, ty), l, self.fl, self.col("text"), q, a); ty += lh(self.fl)
                for l in de: masked(img, (tx, ty), l, self.fd, self.col("muted"), clamp((t - cs[i] - 0.1) / 0.5), a); ty += lh(self.fd)
        else:
            ly = y + 30 * u * k; xs = [ox + W / n * (i + 0.5) for i in range(n)]
            line(img, [(ox, ly), (ox + W * ease_out_expo(t / 0.6), ly)], self.col("neutral"), lw, a)
            last = max([i for i in range(n) if t >= cs[i]] + [-1])
            if last >= 0:
                x_from = xs[last - 1] if last > 0 else ox
                prog = x_from + (xs[last] - x_from) * ease_out_expo((t - cs[last]) / 0.5)
                line(img, [(ox, ly), (prog, ly)], self.col("accent"), lw, a)
            for i, (la, de) in enumerate(self.txt):
                q = revealed[i]
                rr = r * (lerp(0.4, 1, ease_out_back(q)) if q > 0 else 0.7)
                rect(img, (xs[i] - rr, ly - rr, xs[i] + rr, ly + rr), self.col("accent") if q > 0 else self.col("neutral"), rr, a)
                ty = ly + 40 * u * k
                for l in la: masked(img, (xs[i], ty), l, self.fl, self.col("text"), q, a, "center"); ty += lh(self.fl)
                for l in de: masked(img, (xs[i], ty), l, self.fd, self.col("muted"), clamp((t - cs[i] - 0.1) / 0.5), a, "center"); ty += lh(self.fd)


class Cards(Component):
    """Stacked cards for distinct points. params: title, items[{title, body}], numbered(true), columns(auto), cues."""
    width = (0.44, 0.88)
    full_width = (0.86, 0.86)
    def measure(self, maxw, maxh):
        p, u, k = self.p, self.u, self.k; self.maxw = maxw; it = p.get("items", []); n = max(1, len(it))
        self.cols = p.get("columns") or (n if (maxw > 1200 * self.u and n <= 4) else (2 if maxw > 1200 * self.u else 1))
        self.ft = self.F("font_semibold", 40); self.fn = self.F("font_bold", 26); self.fc = self.F("font_bold", 36); self.fb = self.F("font_regular", 29)
        self.gap = 26 * u * k; self.cp = 32 * u * k
        self.cw = (maxw - self.gap * (self.cols - 1)) / self.cols; iw = self.cw - self.cp * 2
        self.tl = wrap(self.ft, p.get("title", ""), maxw) if p.get("title") else []
        self.cards = [(wrap(self.fc, x.get("title", ""), iw), wrap(self.fb, x.get("body", ""), iw)) for x in it]
        numh = (lh(self.fn) + 14 * u * k) if p.get("numbered", True) else 0
        self.chs = [self.cp * 2 + numh + lh(self.fc) * len(a_) + (lh(self.fb) * len(b_) + 8 * u * k if b_ else 0) for a_, b_ in self.cards]
        rows = math.ceil(n / self.cols)
        self.rowh = [max(self.chs[r * self.cols:(r + 1) * self.cols]) for r in range(rows)]
        self.th = lh(self.ft) * len(self.tl) + (30 * u * k if self.tl else 0)
        self.cue_list = self.cues(n, first=0.25)
        return maxw, self.th + sum(self.rowh) + self.gap * (rows - 1)

    def draw(self, img, ox, oy, t, a):
        p, u, k = self.p, self.u, self.k; y = oy; cs = self.cue_list
        for l in self.tl: masked(img, (ox, y), l, self.ft, self.col("text"), clamp(t / 0.45), a); y += lh(self.ft)
        y += 30 * u * k if self.tl else 0
        for i, (ti, bo) in enumerate(self.cards):
            r_, c_ = divmod(i, self.cols); q = clamp((t - cs[i]) / 0.5)
            if q <= 0: continue
            x0 = ox + c_ * (self.cw + self.gap); y0 = y + sum(self.rowh[:r_]) + self.gap * r_ + (1 - ease_out_cubic(q)) * 24 * u
            hh = self.rowh[r_]
            rect(img, (x0, y0, x0 + self.cw, y0 + hh), (mix(self.T["panel"], self.T["text"], 0.07) if self.T.get("_surface") == "light" else mix(self.T["panel"], "#FFFFFF", 0.06)), self.T["radius"] * u, a * q)
            rect(img, (x0, y0, x0 + 6 * u * k, y0 + hh), self.col("accent"), 0, a * q)
            yy = y0 + self.cp; xx = x0 + self.cp
            if p.get("numbered", True):
                text(img, (xx, yy), f"{i + 1:02d}", self.fn, self.col("accent"), a * q); yy += lh(self.fn) + 14 * u * k
            for l in ti: masked(img, (xx, yy), l, self.fc, self.col("text"), q, a); yy += lh(self.fc)
            yy += 8 * u * k
            for l in bo: masked(img, (xx, yy), l, self.fb, self.col("muted"), clamp((t - cs[i] - 0.12) / 0.5), a); yy += lh(self.fb)


class Checklist(Component):
    max_full = 1100
    """Actionable takeaways. params: title, items[], marker('check'|'number'|'dot'), cues[per item]."""
    width = (0.42, 0.86)
    def measure(self, maxw, maxh):
        p, u, k = self.p, self.u, self.k
        self.ft = self.F("font_semibold", 46); self.fi = self.F("font_regular", 38)
        self.mk = 34 * u * k; self.ig = 22 * u * k
        self.tl = wrap(self.ft, p.get("title", ""), maxw) if p.get("title") else []
        self.items = [wrap(self.fi, x, maxw - self.mk - 24 * u * k) for x in p.get("items", [])]
        h = lh(self.ft) * len(self.tl) + (28 * u * k if self.tl else 0) + sum(len(x) * lh(self.fi) for x in self.items) + self.ig * max(0, len(self.items) - 1)
        self.cue_list = self.cues(len(self.items), first=0.35)
        return maxw, h

    def draw(self, img, ox, oy, t, a):
        p, u, k = self.p, self.u, self.k; y = oy; cs = self.cue_list
        for l in self.tl: masked(img, (ox, y), l, self.ft, self.col("text"), clamp(t / 0.45), a); y += lh(self.ft)
        if self.tl: y += 28 * u * k
        for i, ls in enumerate(self.items):
            q = clamp((t - cs[i]) / 0.45)
            if q > 0:
                cy0 = y + asc(self.fi) * 0.55; r = self.mk / 2 * lerp(0.5, 1, ease_out_back(q))
                M = int(self.mk) + 4; lay = Image.new("RGBA", (M, M), (0, 0, 0, 0)); d = ImageDraw.Draw(lay); cx = cy = M / 2
                d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=self.col("accent"))
                m = p.get("marker", "check")
                if m == "check":
                    kk = r * 0.48; d.line([(cx - kk, cy), (cx - kk * 0.2, cy + kk * 0.7), (cx + kk, cy - kk * 0.6)], fill=self.col("bg"), width=max(2, int(5 * u * k)), joint="curve")
                elif m == "number":
                    nf = font(self.T["font_bold"], self.mk * 0.6); s = str(i + 1)
                    d.text((cx - tw(nf, s) / 2, cy - asc(nf) * 0.55), s, font=nf, fill=self.col("bg"))
                comp(img, lay, (ox + self.mk / 2 - M / 2, cy0 - M / 2), a * clamp(q * 2))
                for j, l in enumerate(ls): masked(img, (ox + self.mk + 24 * u * k, y + j * lh(self.fi)), l, self.fi, self.col("text"), q, a)
            y += len(ls) * lh(self.fi) + self.ig


class Flowchart(Component):
    """Process / decision flow. params: nodes[{id, label, kind:'step'|'decision'|'end'}], edges[{from, to, label}],
    direction('auto'|'right'|'down'), cues[per node in reveal order]."""
    width = (0.6, 0.9)
    full_width = (0.88, 0.88)
    def measure(self, maxw, maxh):
        p, u = self.p, self.u; nodes = p.get("nodes", []); edges = p.get("edges", [])
        ids = [n["id"] for n in nodes]; lvl = {i: 0 for i in ids}
        for _ in range(len(ids)):
            for e in edges:
                if e["from"] in lvl and e["to"] in lvl: lvl[e["to"]] = max(lvl[e["to"]], lvl[e["from"]] + 1)
        L = max(lvl.values()) + 1 if lvl else 1
        levels = [[n for n in nodes if lvl[n["id"]] == i] for i in range(L)]
        self.down = p.get("direction", "auto") == "down" or (p.get("direction", "auto") == "auto" and (self.c.vertical or L > 4))
        M = max(len(l) for l in levels) if levels else 1
        k = self.k
        while True:
            self.fn = self.F("font_semibold", 32 * k / self.k); self.fe = self.F("font_regular", 24 * k / self.k)
            gx, gy = 70 * u * k, 40 * u * k
            along, across = (L, M) if not self.down else (L, M)
            nw = (maxw - gx * (L - 1)) / L if not self.down else (maxw - gx * (M - 1)) / M
            nw = min(nw, 420 * u * k)
            lines = {n["id"]: wrap(self.fn, n.get("label", ""), nw - 40 * u * k) for n in nodes}
            nh = max([len(x) for x in lines.values()] + [1]) * lh(self.fn) + 44 * u * k
            if not self.down: W_, H_ = L * nw + (L - 1) * gx, M * nh + (M - 1) * gy
            else: W_, H_ = M * nw + (M - 1) * gx, L * nh + (L - 1) * gy * 1.6
            if (H_ <= maxh and W_ <= maxw) or k < 0.4: break
            k *= 0.9
        self.nw, self.nh, self.gx, self.gy, self.lines = nw, nh, gx, gy, lines; self.kk = k
        self.pos = {}
        for li, lvn in enumerate(levels):
            for j, n in enumerate(lvn):
                off = (M - len(lvn)) / 2
                if not self.down: x, y = li * (nw + gx), (j + off) * (nh + gy)
                else: x, y = (j + off) * (nw + gx), li * (nh + gy * 1.6)
                self.pos[n["id"]] = (x, y)
        self.order = [n["id"] for lv in levels for n in lv]
        self.cue_list = self.cues(len(self.order), first=0.25)
        self.W_, self.H_ = W_, H_
        return W_, H_

    def draw(self, img, ox, oy, t, a):
        p, u, k = self.p, self.u, self.kk; cs = dict(zip(self.order, self.cue_list)); nodes = {n["id"]: n for n in p.get("nodes", [])}
        for e in p.get("edges", []):
            if e["from"] not in self.pos or e["to"] not in self.pos: continue
            (x0, y0), (x1, y1) = self.pos[e["from"]], self.pos[e["to"]]
            if not self.down: A = (ox + x0 + self.nw, oy + y0 + self.nh / 2); B = (ox + x1 - 6 * u, oy + y1 + self.nh / 2)
            else: A = (ox + x0 + self.nw / 2, oy + y0 + self.nh); B = (ox + x1 + self.nw / 2, oy + y1 - 6 * u)
            q = ease_in_out((t - (cs[e["to"]] - 0.35)) / 0.4)
            arrow(img, A, B, self.col("muted"), max(2, 3 * u * k), 18 * u * k, a, q)
            if e.get("label") and q >= 1:
                text(img, ((A[0] + B[0]) / 2, (A[1] + B[1]) / 2 - lh(self.fe) - 4 * u), e["label"], self.fe, self.col("accent"), a * clamp((t - cs[e["to"]]) / 0.3), align="center")
        for nid, (x, y) in self.pos.items():
            q = clamp((t - cs[nid]) / 0.45)
            if q <= 0: continue
            n = nodes[nid]; kind = n.get("kind", "step"); dy = (1 - ease_out_cubic(q)) * 16 * u
            X, Y = ox + x, oy + y + dy
            fill = self.col("accent") if kind == "end" else (rgba(self.T["node_fill"]) if self.T.get("node_fill") else mix(self.T["panel"], "#FFFFFF", 0.07))
            rect(img, (X, Y, X + self.nw, Y + self.nh), fill, self.T["radius"] * u, a * q,
                 outline=self.col("accent") if kind == "decision" else None, width=max(2, 3 * u * k))
            ls = self.lines[nid]; ty = Y + (self.nh - len(ls) * lh(self.fn)) / 2
            for l in ls:
                tc = self.col("bg") if kind == "end" else (rgba(self.T["node_text"]) if self.T.get("node_text") else self.col("text"))
                text(img, (X + self.nw / 2, ty), l, self.fn, tc, a * q, align="center"); ty += lh(self.fn)


class Definition(Component):
    max_full = 1100
    """Definition card. params: term, part ('noun'), definition, example."""
    width = (0.42, 0.86)
    def measure(self, maxw, maxh):
        p, u, k = self.p, self.u, self.k; self.maxw = maxw
        self.ft = self.F("font_display", 72); self.fp = self.F("font_regular", 28); self.fd = self.F("font_regular", 36); self.fe = self.F("font_regular", 30)
        while tw(self.ft, p.get("term", "")) > maxw and self.ft.size > 24: self.ft = font(self.T["font_display"], self.ft.size * 0.9)
        self.dl = wrap(self.fd, p.get("definition", ""), maxw); self.el_ = wrap(self.fe, p.get("example", ""), maxw) if p.get("example") else []
        h = asc(self.ft) + lh(self.ft) * 0.15 + (lh(self.fp) if p.get("part") else 0) + 34 * u * k + lh(self.fd) * len(self.dl) + ((24 * u * k + lh(self.fe) * len(self.el_)) if self.el_ else 0)
        self.cue_list = self.cues(3, first=0.05, gap=0.45)
        return maxw, h

    def draw(self, img, ox, oy, t, a):
        p, u, k = self.p, self.u, self.k; cs = self.cue_list; y = oy
        masked(img, (ox, y), p.get("term", ""), self.ft, self.col("text"), clamp((t - cs[0]) / 0.5), a, rise=0.6)
        y += asc(self.ft) + lh(self.ft) * 0.15
        if p.get("part"):
            text(img, (ox, y), p["part"], self.fp, self.col("accent"), a * clamp((t - cs[0] - 0.2) / 0.4)); y += lh(self.fp)
        rect(img, (ox, y + 14 * u * k, ox + 90 * u * k * ease_out_expo((t - cs[1]) / 0.5), y + 18 * u * k), self.col("accent"), 0, a)
        y += 34 * u * k
        for l in self.dl: masked(img, (ox, y), l, self.fd, self.col("text"), clamp((t - cs[1]) / 0.5), a); y += lh(self.fd)
        if self.el_:
            y += 24 * u * k
            for l in self.el_: masked(img, (ox, y), l, self.fe, self.col("muted"), clamp((t - cs[2]) / 0.5), a); y += lh(self.fe)


class ImageCard(Component):
    """User-supplied picture / screenshot / chart. params: path, caption, border('accent'|'none'), radius."""
    wants_panel = False
    width = (0.45, 0.82)
    def measure(self, maxw, maxh):
        p = self.p; im = Image.open(self.c.path(p["path"])).convert("RGBA")
        s = min(maxw / im.width, maxh * 0.9 / im.height)
        self.im = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)
        r = int(p.get("radius", 18) * self.u); self.r = r
        m = Image.new("L", self.im.size, 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, self.im.width - 1, self.im.height - 1), radius=r, fill=255)
        self.im.putalpha(Image.composite(self.im.getchannel("A"), Image.new("L", self.im.size, 0), m))
        self.fc = self.F("font_regular", 30)
        self.cl = wrap(self.fc, p.get("caption", ""), self.im.width) if p.get("caption") else []
        self.cue_list = [0]
        return self.im.width, self.im.height + (20 * self.u + lh(self.fc) * len(self.cl) if self.cl else 0)

    def draw(self, img, ox, oy, t, a):
        q = clamp(t / max(0.2, self.el.intro)); sc = lerp(0.94, 1, ease_out_cubic(q)); al = a * ease_out_cubic(q)
        im = self.im if sc >= 0.999 else self.im.resize((max(1, int(self.im.width * sc)), max(1, int(self.im.height * sc))), Image.BILINEAR)
        x = ox + (self.im.width - im.width) / 2; y = oy + (self.im.height - im.height) / 2 + (1 - ease_out_cubic(q)) * 20 * self.u
        shadow(img, (x, y, x + im.width, y + im.height), self.r, 18 * self.u, 0.35 * al)
        if self.p.get("border", "none") != "none":
            b = 4 * self.u; rect(img, (x - b, y - b, x + im.width + b, y + im.height + b), rgba(self.T.get(self.p["border"], self.p["border"])), self.r + b, al)
        comp(img, im, (x, y), al)
        yy = oy + self.im.height + 20 * self.u
        for l in self.cl: text(img, (ox + self.im.width / 2, yy), l, self.fc, self.col("muted"), al, align="center"); yy += lh(self.fc)


class EndCard(Component):
    max_full = 1300
    """Closing CTA (full_screen). params: headline, subline, button, logo(true)."""
    wants_panel = False
    def measure(self, maxw, maxh):
        p, u, k = self.p, self.u, self.k; self.maxw = maxw
        self.fh, self.hl = fit_font(self.T["font_display"], 84 * u * k, p.get("headline", ""), maxw, 3)
        self.fs = self.F("font_regular", 38); self.fb = self.F("font_bold", 34)
        self.sl = wrap(self.fs, p.get("subline", ""), maxw) if p.get("subline") else []
        self.logo = None; lp = self.c.path(self.T.get("logo")) if p.get("logo", True) else None
        if lp and os.path.isfile(lp):
            im = Image.open(lp).convert("RGBA"); hh = 100 * u * k; self.logo = im.resize((int(im.width * hh / im.height), int(hh)), Image.LANCZOS)
        self.bh = 92 * u * k if p.get("button") else 0
        h = (self.logo.height + 54 * u * k if self.logo else 0) + lh(self.fh) * len(self.hl) + (26 * u * k + lh(self.fs) * len(self.sl) if self.sl else 0) + (56 * u * k + self.bh if self.bh else 0)
        self.cue_list = [0.25, 0.4, 0.65, 0.85]
        return maxw, h

    def draw(self, img, ox, oy, t, a):
        p, u, k = self.p, self.u, self.k; cx = ox + self.maxw / 2; y = oy; cs = self.cue_list
        if self.logo:
            q = clamp((t - cs[0]) / 0.5); comp(img, self.logo, (cx - self.logo.width / 2, y + (1 - ease_out_cubic(q)) * 16 * u), a * q); y += self.logo.height + 54 * u * k
        for i, l in enumerate(self.hl): masked(img, (cx, y), l, self.fh, self.col("text"), clamp((t - cs[1] - i * 0.08) / 0.55), a, "center"); y += lh(self.fh)
        if self.sl:
            y += 26 * u * k
            for l in self.sl: masked(img, (cx, y), l, self.fs, self.col("muted"), clamp((t - cs[2]) / 0.5), a, "center"); y += lh(self.fs)
        if self.bh:
            y += 56 * u * k; q = clamp((t - cs[3]) / 0.45); bt = p["button"]; bw = tw(self.fb, bt) + 100 * u * k
            sc = lerp(0.9, 1, ease_out_cubic(q)); w2, h2 = bw * sc, self.bh * sc
            rect(img, (cx - w2 / 2, y + (self.bh - h2) / 2, cx + w2 / 2, y + (self.bh + h2) / 2), self.col("accent"), h2 / 2, a * q)
            text(img, (cx, y + (self.bh - asc(self.fb)) / 2 - 3 * u), bt, self.fb, self.col("bg"), a * q, align="center")


COMPONENTS = {
    "kinetic_text": KineticText, "headline": KineticText, "question": KineticText, "statement": KineticText,
    "counter": Counter, "stat": Counter,
    "number_decomposition": NumberDecomposition,
    "comparison": Comparison, "bar_chart": BarChart, "line_chart": LineChart,
    "timeline": Timeline, "cards": Cards, "checklist": Checklist, "bullets": Checklist,
    "flowchart": Flowchart, "definition": Definition, "image": ImageCard, "end_card": EndCard, "cta": EndCard,
}

# ============================================================================ standalone elements
class LowerThird(Element):
    """Name + title. scene params: name, title, style('bar'|'clean'), position(bottom-left)."""
    kind = "lower_third"
    def __init__(self, ctx, scene):
        a, b = ctx.tm.out(scene["start"]), ctx.tm.out(scene["end"])
        super().__init__(ctx, a, b - a, scene.get("intro", 0.6), scene.get("outro", 0.4)); self.scene = scene
        p = scene.get("params", {}); self.p = p; c = ctx; u = c.u * SS
        self.fn = font(self.T["font_bold"], p.get("name_size", 46) * u); self.ft = font(self.T["font_regular"], p.get("title_size", 28) * u)
        self.pad = 26 * u; self.bar = 6 * u; self.gap = 8 * u
        self.pw = self.bar + self.pad * 2 + max(tw(self.fn, p.get("name", "")), tw(self.ft, p.get("title", "")))
        self.ph = self.pad * 2 + asc(self.fn) + (self.gap + asc(self.ft) if p.get("title") else 0)
        self.w, self.h = int(self.pw / SS) + 4, int(self.ph / SS) + 26
        self.x, self.y = c.place(self.w, self.h, scene.get("position", "bottom-left"), scene.get("offset", (0, 0)))

    def settle(self): return self.intro + 0.9

    def draw(self, img, t):
        u = self.u; out = self.pout(t); p = self.p
        wipe = self.pin(t, 0, self.intro * 0.9, ease_out_expo) * out
        y0 = 4 * u
        if p.get("style", "bar") == "bar":
            shadow(img, (0, y0, self.pw * wipe, y0 + self.ph), self.T["radius"] * u, 14 * u, self.T["shadow"] * out)
            rect(img, (0, y0, self.pw * wipe, y0 + self.ph), rgba(self.T["panel"], int(self.T["panel_alpha"])), self.T["radius"] * u * 0.6)
        bh = self.ph * self.pin(t, 0, self.intro * 0.45)
        rect(img, (0, y0 + (self.ph - bh) / 2, self.bar, y0 + (self.ph + bh) / 2), rgba(self.T["accent"]), 0, out)
        tx = self.bar + self.pad
        masked(img, (tx, y0 + self.pad), p.get("name", ""), self.fn, rgba(self.T["text"]), self.pin(t, 0.15, 0.55), out)
        if p.get("title"):
            masked(img, (tx, y0 + self.pad + asc(self.fn) + self.gap), p["title"], self.ft, rgba(self.T["muted"]), self.pin(t, 0.28, 0.55), out)


class Callout(Element):
    """Labeled callout pointing at something in the frame. params: label, target [x, y] frame fractions."""
    kind = "callout"
    def __init__(self, ctx, scene):
        a, b = ctx.tm.out(scene["start"]), ctx.tm.out(scene["end"])
        super().__init__(ctx, a, b - a, scene.get("intro"), scene.get("outro")); self.scene = scene
        p = scene.get("params", {}); c = ctx; u = c.u * SS
        self.f = font(self.T["font_semibold"], p.get("size", 32) * u)
        lw = tw(self.f, p.get("label", "")) + 44 * u; lhh = lh(self.f) + 26 * u
        tx, ty = p.get("target", [0.5, 0.5]); TX, TY = tx * c.W, ty * c.H
        dx = -1 if tx > 0.5 else 1; dy = -1 if ty > 0.5 else 1
        LX = TX + dx * 0.12 * c.W - (lw / SS if dx < 0 else 0); LY = TY + dy * 0.1 * c.H - lhh / SS / 2
        L, T_, R, B = c.safe_box(); LX = clamp(LX, L, R - lw / SS); LY = clamp(LY, T_, B - lhh / SS)
        x0 = min(TX, LX) - 20; y0 = min(TY, LY) - 20; x1 = max(TX, LX + lw / SS) + 20; y1 = max(TY, LY + lhh / SS) + 20
        self.x, self.y, self.w, self.h = int(x0), int(y0), int(x1 - x0), int(y1 - y0)
        self.T_ = ((TX - x0) * SS, (TY - y0) * SS); self.Lb = ((LX - x0) * SS, (LY - y0) * SS, lw, lhh); self.p = p
    def draw(self, img, t):
        u = self.u; out = self.pout(t); (tx, ty) = self.T_; (lx, ly, lw, lhh) = self.Lb
        q = self.pin(t, 0, 0.35); r = 10 * u * lerp(0.3, 1, ease_out_back(q))
        rect(img, (tx - r * 2.2, ty - r * 2.2, tx + r * 2.2, ty + r * 2.2), rgba(self.T["accent"], 70), r * 2.2, out * q)
        rect(img, (tx - r, ty - r, tx + r, ty + r), rgba(self.T["accent"]), r, out)
        anchor = (lx + (lw if lx + lw / 2 < tx else 0), ly + lhh / 2)
        q2 = ease_out_expo((t - 0.2) / 0.45); line(img, [(tx, ty), (lerp(tx, anchor[0], q2), lerp(ty, anchor[1], q2))], rgba(self.T["accent"]), max(2, 3 * u), out)
        q3 = clamp((t - 0.45) / 0.4)
        rect(img, (lx, ly, lx + lw, ly + lhh), rgba(self.T["panel"], int(self.T["panel_alpha"])), self.T["radius"] * u, out * q3)
        masked(img, (lx + 22 * u, ly + 13 * u), self.p.get("label", ""), self.f, rgba(self.T["text"]), q3, out)


class Logo(Element):
    kind = "logo"
    def __init__(self, ctx, g):
        st = float(g.get("start", 0.5)); en = float(g.get("end", ctx.duration - 0.2))
        super().__init__(ctx, st, en - st, 0.6, 0.5)
        p = ctx.path(g.get("path") or self.T.get("logo"))
        if not p or not os.path.isfile(p): raise SystemExit(f"logo not found: {p}")
        im = Image.open(p).convert("RGBA"); h = g.get("height", 70) * ctx.u
        self.im = im.resize((max(1, int(im.width * h / im.height * SS)), max(1, int(h * SS))), Image.LANCZOS)
        self.w, self.h = int(self.im.width / SS) + 2, int(self.im.height / SS) + 2
        self.x, self.y = ctx.place(self.w, self.h, g.get("position", "top-right"), g.get("offset", (0, 0))); self.op = g.get("opacity", 0.85)
        self.hide = []
    def settle(self): return None if self.hide else self.intro + 0.05

    def draw(self, img, t):
        if any(a <= self.start + t < b for a, b in self.hide): return
        comp(img, self.im, (0, 0), self.pin(t) * self.pout(t) * self.op)


class ProgressBar(Element):
    kind = "progress_bar"
    def __init__(self, ctx, g):
        super().__init__(ctx, 0, ctx.duration, 0, 0)
        self.h = max(2, int(g.get("height", 6) * ctx.u)); self.w = ctx.W
        self.y = 0 if g.get("position", "top") == "top" else ctx.H - self.h; self.color = g.get("color", "accent")
    def draw(self, img, t):
        W, H = img.size; rect(img, (0, 0, W, H), (255, 255, 255, 50)); rect(img, (0, 0, W * clamp(t / self.dur), H), rgba(self.T.get(self.color, self.color)))


class Disclosure(Element):
    """Persistent footnote text for a time range. params: text, start, end (source s), position('bottom')."""
    kind = "disclosure"
    def __init__(self, ctx, g):
        a, b = ctx.tm.out(g["start"]), ctx.tm.out(g["end"])
        super().__init__(ctx, a, b - a, 0.3, 0.3); u = ctx.u * SS
        self.f = font(self.T["font_regular"], g.get("size", 24) * u)
        self.lines = wrap(self.f, g["text"], ctx.W * 0.86 * SS)
        self.w = ctx.W; self.h = int((lh(self.f) * len(self.lines) + 20 * u) / SS) + 2
        L, T_, R, B = ctx.safe_box()
        self.x = 0; self.y = int(B - self.h) if g.get("position", "bottom") == "bottom" else int(T_)
        self.shadow_px = 3   # dark drop shadow for footage; the legibility pass drops it on light backgrounds
    def settle(self): return self.intro + 0.05
    def retone(self, toks): self.T = toks

    def draw(self, img, t):
        a = self.pin(t) * self.pout(t); y = 10 * self.u
        for l in self.lines:
            text(img, (img.width / 2, y), l, self.f, rgba(self.T["muted"]), a, align="center", shadow_px=int(self.shadow_px * self.u)); y += lh(self.f)


class Captions(Element):
    """Word-synced captions on the output timeline (words already mapped through cuts).
    One caption identity across every look ("Advisor Standard", Renom): Inter Display, sentence case, white
    with a soft shadow (no hard outline), the spoken word turns the accent colour, phrases fade up gently.
    Styles: highlight (default) | plain (no active word) | box (opt-in social: accent box on the spoken word)
    | strip (editorial bar per line) | stack (1-3 words beside the speaker card on a grid board).
    Phrasing comes from mg_text: phrases end at punctuation and pauses, never on "the"/"your"/"and", never split
    "$1.5 million", and hold long enough to read.
    config: style, size, position (centre y fraction), max_words, max_width, font, color, active_color,
    keywords [..] (always accent), uppercase (explicit only), stroke (explicit only), hide/_hide, _only."""
    kind = "captions"
    BASE_FONT = "InterDisplay-Bold.otf"
    def __init__(self, ctx, words, cfg):
        from mg_text import normalize_words, chunk, two_lines, bare
        self._two_lines, self._bare = two_lines, bare
        c = ctx
        self.words = normalize_words(words) or [dict(w, text=str(w["word"]).strip(), _p="") for w in words]
        st = self.words[0]["start"]; en = self.words[-1]["end"] + 0.7
        super().__init__(ctx, st, en - st, 0, 0)
        self.cfg = cfg; T = self.T
        style = cfg.get("style", T["caption_style"])
        if style == "reveal": style = "highlight"   # retired: too small, off-centre while building
        if style == "stack" and getattr(c, "canvas", None) is None and not cfg.get("_force_stack"): style = "highlight"
        self.style = style
        strip = style == "strip"; stack = style == "stack"
        v = c.vertical
        if strip: dsize, dfont = (64 if v else 46), (T.get("caption_font") or "PlayfairDisplay-Medium.ttf")
        elif stack: dsize, dfont = (T["caption_size"] or 84), (T.get("caption_font") or "Montserrat-Black.ttf")
        else: dsize, dfont = (64 if v else 48), self.BASE_FONT
        self._fname = cfg.get("font") or dfont
        self._size = float(cfg.get("size") or dsize) * c.u * SS
        self.f = font(self._fname, self._size)
        self.stroke = int(cfg["stroke"] * self.u) if cfg.get("stroke") else 0
        self.maxw = c.W * float(cfg.get("max_width") or ((0.74 if stack else 0.74 if strip else 0.72) if v else (0.62 if stack else 0.70))) * SS
        mw = int(cfg.get("max_words") or (3 if stack else (5 if v else 7)))
        target = 2 if stack else (4 if v else 5)
        self.lines_max = 1 if (stack or strip) else 2
        if cfg.get("uppercase") is True:
            for w in self.words: w["text"] = w["text"].upper()
        self.keywords = {bare(k) for k in (cfg.get("keywords") or []) if bare(k)}
        self.space = tw(self.f, " ") + (6 * self.u if style == "box" else 0)
        sp = self.space
        def fits(ph):
            ws = [tw(self.f, w["text"]) for w in ph]; tot = sum(ws) + sp * (len(ws) - 1)
            if tot <= self.maxw: return True
            if self.lines_max < 2: return False
            k = two_lines([w["text"] for w in ph], ws, sp, self.maxw)
            return max(sum(ws[:k]) + sp * (k - 1), sum(ws[k:]) + sp * (len(ws) - k - 1)) <= self.maxw
        self.phrases = chunk(self.words, fits, max_words=mw, target=target, min_dur=0.5 if stack else 0.8, lone=0.3 if stack else 2.5)
        for i, ph in enumerate(self.phrases):
            nxt = self.phrases[i + 1][0]["start"] if i + 1 < len(self.phrases) else None
            end = ph[-1]["end"] + 0.6 if nxt is None else min(nxt, ph[-1]["end"] + 0.6)
            if nxt is not None: end = max(end, min(nxt, ph[0]["start"] + 0.8))   # long enough to read
            ph[0]["_end"] = end
            ph[0]["_fade"] = nxt is None or nxt - ph[-1]["end"] >= 0.3     # a pause follows: fade, else hard replace
            self._layout(ph)
        self.mult = 1.32 if strip else (1.0 if stack else 1.0)
        self.L = lh(self.f) * self.mult
        nl = max(ph[0]["_nl"] for ph in self.phrases)
        self.w = c.W; self.h = int((self.L * nl + 60 * self.u) / SS) + 2
        cy = cfg.get("position", (0.70 if v else 0.84) if strip else (0.70 if v else 0.86))
        self.x = 0; self.y = int(clamp(cy * c.H - self.h / 2, 0, c.H - self.h))
        self.hide = [tuple(x) for x in cfg.get("_hide", [])]
        self.only = [tuple(x) for x in cfg.get("_only", [])]
    def _font(self, k):
        k = round(k, 2)
        if k >= 0.995: return self.f
        cache = self.__dict__.setdefault("_fcache", {})
        if k not in cache: cache[k] = font(self._fname, self._size * k)
        return cache[k]
    def _layout(self, ph):
        """Lines for a phrase: one line when it fits, else two balanced lines; a word too long for the
        box shrinks the phrase's type instead of running off the edge."""
        k = 1.0
        for _ in range(4):
            f = self._font(k); sp = tw(f, " ") + (6 * self.u if self.style == "box" else 0)
            ws = [tw(f, w["text"]) for w in ph]
            br = self._two_lines([w["text"] for w in ph], ws, sp, self.maxw) if self.lines_max > 1 else 0
            lines = [list(range(len(ph)))] if br == 0 else [list(range(br)), list(range(br, len(ph)))]
            lw = [sum(ws[i] for i in ln) + sp * (len(ln) - 1) for ln in lines]
            if max(lw) <= self.maxw or k <= 0.6: break
            k = max(0.6, k * self.maxw / max(lw) * 0.99)
        for li, ln in enumerate(lines):
            x = -lw[li] / 2
            for i in ln: ph[i]["_l"], ph[i]["_x"], ph[i]["_w"] = li, x, ws[i]; x += ws[i] + sp
        ph[0]["_nl"] = len(lines); ph[0]["_k"] = k
    def mode_at(self, T_):
        c = self.c
        if getattr(c, "canvas", None): return c.canvas_mode_at(T_)
        return self.cfg.get("mode", "dark")
    def hidden(self, T_):
        if self.only and not any(a <= T_ < b for a, b in self.only): return True
        return any(a <= T_ < b for a, b in self.hide)
    def _idx_at(self, T_):
        return next((i for i, p in enumerate(self.phrases) if p[0]["start"] - 0.05 <= T_ < p[0]["_end"]), None)
    def frame_key(self, t):
        T_ = self.start + t
        if self.hidden(T_): return "hidden"
        i = self._idx_at(T_)
        if i is None: return "empty"
        p = self.phrases[i]; age = T_ - p[0]["start"]
        if p[0]["_fade"] and p[0]["_end"] - T_ < 0.11: return None          # fading out
        if self.style == "stack": return None if age < 0.1 else ("stack", i, self.mode_at(T_))
        if age < 0.17: return None                                          # fading up
        if self.style == "strip" and not self.cfg.get("highlight"): return ("strip", i)
        if self.style == "plain": return ("plain", i)
        act = max([j for j, w in enumerate(p) if w["start"] <= T_] + [-1])
        if act >= 0 and T_ - p[act]["start"] < (0.09 if self.style == "box" else 0.07): return None
        return (i, act)
    def phrase_at(self, T_):
        if self.hidden(T_): return None
        i = self._idx_at(T_)
        return None if i is None else self.phrases[i]
    def halo_at(self, t):
        ph = self.phrase_at(self.start + t)
        return ph[0].get("_halo", self.halo) if ph else None
    def shadow_at(self, t):
        """The soft shadow stack sits under light text on the picture (never under dark ink, a strip bar or a board glow)."""
        if self.style in ("strip", "stack") or self.cfg.get("shadow") is False: return None
        ph = self.phrase_at(self.start + t)
        if not ph or ph[0].get("_halo"): return None
        col = self.cfg.get("color") or ph[0].get("_T", self.T).get("text", "#FFFFFF")
        col = ph[0].get("_T", self.T).get(col, col)
        return 1.0 if rel_lum(col) > 0.45 else None
    def draw(self, img, t):
        # the legibility pass can give a phrase its own colours / stroke (the background behind captions changes)
        ph = self.phrase_at(self.start + t)
        if not ph: return
        T0, s0 = self.T, self.stroke
        self.T = ph[0].get("_T", T0); self.stroke = ph[0].get("_stroke", s0)
        try: self._draw(img, t, ph)
        finally: self.T, self.stroke = T0, s0
    def _alpha(self, ph, T_, dur=0.16):
        a = ease_out_quart(clamp((T_ - ph[0]["start"] + 0.05) / dur))
        if ph[0]["_fade"]: a *= clamp((ph[0]["_end"] - T_) / 0.1)
        return a
    def _draw(self, img, t, ph):
        T_ = self.start + t
        u = self.u; W, H = img.size; st = self.style
        f = self._font(ph[0]["_k"]); L = lh(f) * self.mult
        ink = f.getbbox("Hg")   # (_, top, _, bottom) of the ink from the pen origin: boxes and bars fit real letters
        if st == "stack":  # GS captions: 1-3 words, phrase pops in (88% -> 100%), ink on light boards, white on dark, soft bloom
            mode = self.mode_at(T_); pt = clamp((T_ - ph[0]["start"] + 0.05) / 0.09); sc = lerp(0.88, 1.0, ease_out_cubic(pt))
            if ph[0]["_fade"]: pt *= clamp((ph[0]["_end"] - T_) / 0.1)
            fg = rgba(self.cfg.get("color") or ("#FFFFFF" if mode == "dark" else self.T.get("canvas_ink", "#0B0B0B")))
            glow = (0, 0, 0, 255) if mode == "dark" else (255, 255, 255, 255)
            y0 = (H - L * ph[0]["_nl"]) / 2; lines = {}
            for w in ph: lines.setdefault(w["_l"], []).append(w)
            for li, ws in lines.items():
                s_ = " ".join(w["text"] for w in ws)
                glow_text(img, (W / 2, y0 + li * L), s_, f, fg, glow=glow, glow_px=(16 if mode == "dark" else 12) * u,
                          glow_a=0.55 if mode == "dark" else 0.9, alpha=pt, align="center", scale=sc)
            return
        a = self._alpha(ph, T_); rise = (1 - ease_out_quart(clamp((T_ - ph[0]["start"] + 0.05) / 0.16))) * 10 * u
        y0 = (H - L * ph[0]["_nl"]) / 2 + rise
        if st == "strip":  # editorial strip: a bar per line (92%), serif type, simple phrase replacement
            bg = rgba(self.T.get("caption_bg") or self.T["bg"]); bg = bg[:3] + (int(bg[3] * 0.92),); fg = rgba(self.T["text"])
            lines = {}
            for w in ph: lines.setdefault(w["_l"], []).append(w)
            hl = self.cfg.get("highlight", False)
            for li, ws in lines.items():
                x0 = W / 2 + ws[0]["_x"]; x1 = W / 2 + ws[-1]["_x"] + ws[-1]["_w"]; y = y0 + li * L
                rect(img, (x0 - 24 * u, y + ink[1] - 12 * u, x1 + 24 * u, y + ink[3] + 12 * u), bg, 6 * u, a)
                for w in ws:
                    col = rgba(self.T["accent"]) if (hl and w["start"] <= T_ < w["end"] + 0.05) else fg
                    text(img, (W / 2 + w["_x"], y), w["text"], f, col, a)
            return
        act = None
        for w in ph:
            if w["start"] <= T_: act = w
        base = rgba(self.T.get(self.cfg.get("color", "text"), self.cfg.get("color", "text")))
        ac = rgba(self.T.get(self.cfg.get("active_color", "accent"), self.cfg.get("active_color", "accent")))
        if st == "box":
            on_box = (11, 11, 13, 255) if rel_lum(ac) > 0.35 else (255, 255, 255, 255)
        for w in ph:
            x = W / 2 + w["_x"]; y = y0 + w["_l"] * L; is_a = w is act
            wp = ease_out_cubic(clamp((T_ - w["start"]) / (0.08 if st == "box" else 0.06))) if is_a else 0.0
            kw = self._bare(w["text"]) in self.keywords
            col = ac if kw and st != "box" else base
            if st == "highlight" and is_a: col = mix(col, ac, wp) if isinstance(col, tuple) else ac
            if st == "box" and is_a:
                rect(img, (x - 12 * u, y + ink[1] - 8 * u, x + w["_w"] + 12 * u, y + ink[3] + 8 * u), ac, 10 * u, a * wp)
                col = mix(base, on_box, wp)
            text(img, (x, y), w["text"], f, col, a, stroke=self.stroke, stroke_fill=(0, 0, 0, 255))

