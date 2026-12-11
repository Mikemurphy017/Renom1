"""
mg_editorial.py - Contextual Editorial primitives (references/style-contextual-editorial.md).

Registered into COMPONENTS on import:
  editorial_word (mixed_type)  MG01/02/10  oversized serif keyword / mixed-font composition (can sit behind the speaker)
  interruption                 MG11        full-screen brand card, phrases hard-cut in sync with speech
  prompt_bar                   MG04/05/19  simulated input field with typing (variant 'comment' for keyword CTAs)
  logos                        MG06/07     floating logo / wordmark cards with muted-red strike-through
  ledger                       MG12/13     receipt-style card, monospaced figures that change by stage
  chapter                      MG24        compact numbered chapter card
  chat                         MG23        conversation bubbles
  follow_card                  MG20        profile card, Follow -> Following
  collage                      MG08/09     staggered mixed-media collage, or full-frame mosaic
  screenshot                   MG21/13     real screenshot in a minimal window frame
  inset_video                  MG22        video-within-video with a compact label (composited by the renderer)
Simulated interfaces (prompt_bar, chat, follow_card) are illustrations, never evidence: the EDL labels them.
"""
import math, os
from PIL import Image, ImageDraw
from mg_core import *
from mg_components import Component, ImageCard, COMPONENTS

def role_font(T, role):
    return {"serif": T["font_serif"], "display": T["font_display"], "heavy": T["font_heavy"], "italic": T["font_serif_italic"],
            "mono": T["font_mono"], "mono_bold": T["font_mono_bold"], "sans": T["font_bold"], "regular": T["font_regular"]}.get(role, role)

def rotated(layer, deg):
    return layer if abs(deg) < 0.05 else layer.rotate(deg, resample=Image.BICUBIC, expand=True)


class EditorialWord(Component):
    """params: text (one keyword -> oversized serif), or parts [{text, role: serif|heavy|italic|mono|sans, size?, upper?, color?}]
    stacked as a mixed-font composition; width (fraction of frame for fitted parts); shadow (units); cues [per part]."""
    wants_panel = False
    width = (0.92, 0.86)
    def parts(self):
        p = self.p
        if p.get("parts"): return p["parts"]
        return [{"text": p.get("text", ""), "role": p.get("role", "serif"), "upper": p.get("upper", True)}]
    def measure(self, maxw, maxh):
        T = self.T; self.maxw = maxw; fitw = min(maxw, self.c.W * self.p.get("width", 0.84 if self.c.vertical else 0.72) * SS)
        self.items = []
        for i, pt in enumerate(self.parts()):
            s = pt["text"].upper() if pt.get("upper", pt.get("role", "serif") == "serif" and len(self.parts()) == 1) else pt["text"]
            fn = role_font(T, pt.get("role", "serif"))
            if pt.get("size"): f = font(fn, pt["size"] * self.u * self.k)
            else:
                f = font(fn, 200 * self.u); f = font(fn, 200 * self.u * fitw / max(1, tw(f, s)))
                f = font(fn, min(f.size, maxh * 0.8 / max(1, len(self.parts()))))
            while tw(f, s) > maxw and f.size > 20: f = font(fn, f.size * 0.92)
            self.items.append((s, f, pt))
        self.gap = 6 * self.u * self.k
        self.bw = max(tw(f, s) for s, f, _ in self.items)
        self.h = sum(asc(f) + lh(f) * 0.16 for _, f, _ in self.items) + self.gap * (len(self.items) - 1)
        self.cue_list = self.cues(len(self.items), first=0.0, gap=self.T["stagger"] * 2.5)
        self.settle_extra = 0.5
        return self.bw, self.h
    def words_on_screen(self): return sum(len(s.split()) for s, _, _ in self.items)
    def draw(self, img, ox, oy, t, a):
        y = oy; sh = int(self.p.get("shadow", 0) * self.u)
        for i, (s, f, pt) in enumerate(self.items):
            q = clamp((t - self.cue_list[i]) / max(0.15, self.T["intro"]))
            col = rgba(self.T.get(pt.get("color", "text"), pt.get("color", "text")))
            if q > 0:
                ql = ease_out_quart(q)
                text(img, (ox + self.bw / 2, y), s, f, col, a * clamp(q * 1.6), scale=lerp(0.9, 1.0, ql), align="center", shadow_px=sh)
            y += asc(f) + lh(f) * 0.16 + self.gap


class Interruption(Component):
    """Full-screen brand card. params: phrases [{text, size?, role?}] hard-cut on cues (one per phrase), or text."""
    wants_panel = False
    skip_reading_check = True
    def measure(self, maxw, maxh):
        ph = self.p.get("phrases") or [{"text": self.p.get("text", "")}]
        self.items = []
        for x in ph:
            fn = role_font(self.T, x.get("role", self.p.get("role", "serif")))
            n = len(x["text"])
            size = x.get("size") or clamp(260 - n * 9, 110, 240)
            f = font(fn, size * self.u * self.k)
            while tw(f, x["text"]) > maxw * 0.92 and f.size > 20: f = font(fn, f.size * 0.92)
            self.items.append((x["text"], f))
        self.bw, self.bh = maxw, max(asc(f) * 1.3 for _, f in self.items)
        self.cue_list = self.cues(len(self.items), first=0.0, gap=max(0.25, self.el.dur / max(1, len(self.items))))
        self.cue_list[0] = 0.0
        return self.bw, self.bh
    def current(self, t):
        i = 0
        for k, c in enumerate(self.cue_list):
            if t >= c - 1e-6: i = k
        return i
    def frame_key(self, t): return ("phrase", self.current(t))
    def words_on_screen(self): return max(len(s.split()) for s, _ in self.items)
    def draw(self, img, ox, oy, t, a):
        s, f = self.items[self.current(t)]
        text(img, (ox + self.bw / 2, oy + (self.bh - asc(f)) / 2), s, f, self.col("text"), a, align="center")


class PromptBar(Component):
    """Simulated input. params: text, stages [{text, at}] (cumulative text typed by abs time 'at'), type_start (abs),
    placeholder, send_at (abs), variant ('prompt'|'comment'), size."""
    wants_panel = False
    width = (0.62, 0.86)
    simulated = True
    def measure(self, maxw, maxh):
        p, u, k = self.p, self.u, self.k; self.maxw = maxw
        self.comment = p.get("variant") == "comment"
        self.f = font(self.T["font_regular"], p.get("size", 40 if self.comment else 46) * u * k)
        stages = p.get("stages") or [{"text": p.get("text", ""), "at": None}]
        self.full = stages[-1]["text"]
        self.pad = 30 * u * k; self.btn = lh(self.f) + 18 * u * k
        self.av = (lh(self.f) + 24 * u * k) if self.comment else 0
        self.iw = maxw - self.pad * 2 - self.btn - 18 * u * k - (self.av + 18 * u * k if self.comment else 0)
        self.lines_max = len(wrap(self.f, self.full, self.iw)) or 1
        self.fh = self.pad * 1.3 + lh(self.f) * self.lines_max + self.pad * 0.7
        ts = self.el.local(p["type_start"]) if p.get("type_start") is not None else 0.15
        self.sched = []; prev_t, prev_txt = ts, ""
        for i, st in enumerate(stages):
            end = self.el.local(st["at"]) if st.get("at") is not None else max(prev_t + 0.3, self.el.dur - 0.7)
            self.sched.append((prev_t, end, prev_txt, st["text"])); prev_t, prev_txt = end, st["text"]
        self.done_t = prev_t
        self.send_t = self.el.local(p["send_at"]) if p.get("send_at") is not None else self.done_t + 0.25
        self.cue_list = [ts, self.done_t]; self.settle_extra = 0.6
        self.lab = font(self.T["font_semibold"], 30 * u * k) if p.get("label") else None
        return maxw, self.fh + (lh(self.lab) + 12 * u * k if self.lab else 0)
    def typed(self, t):
        txt = ""
        for a0, a1, t0, t1 in self.sched:
            if t >= a1: txt = t1
            elif t >= a0:
                q = (t - a0) / max(1e-3, a1 - a0); n0 = len(t0); txt = t1[:n0 + int(round((len(t1) - n0) * q))]; break
        return txt
    def frame_key(self, t): return ("done",) if t > self.send_t + 0.3 and int(t * 2) % 2 == 0 else (None if t <= self.send_t + 0.3 else ("blink", int(t * 2) % 2))
    def draw(self, img, ox, oy, t, a):
        p, u, k = self.p, self.u, self.k
        q = clamp(t / max(0.15, self.T["intro"])); al = a * ease_out_cubic(q)
        y = oy
        if self.lab:
            text(img, (ox + 8 * u, y), p["label"].upper(), self.lab, self.col("card") if self.T.get("_surface") != "light" else self.col("muted"), al); y += lh(self.lab) + 12 * u * k
        sc = lerp(0.96, 1, ease_out_quart(q)); W = self.maxw * sc; X = ox + (self.maxw - W) / 2
        r = self.fh / 2 if self.lines_max == 1 else 26 * u * k
        shadow(img, (X, y, X + W, y + self.fh), r, 18 * u, 0.25 * al)
        rect(img, (X, y, X + W, y + self.fh), rgba(self.T["card"]), r, al)
        tx = X + self.pad
        if self.comment:
            cy = y + self.fh / 2; R = self.av / 2
            rect(img, (tx, cy - R, tx + 2 * R, cy + R), rgba(self.T["neutral"]), R, al); tx += self.av + 18 * u * k
        cur = self.typed(t); ink = rgba(self.T["ink"])
        lines = wrap(self.f, cur, self.iw) if cur else []
        ty = y + self.pad * 1.3 - (lh(self.f) - asc(self.f)) * 0.2
        if not cur:
            text(img, (tx, ty), p.get("placeholder", "Add a comment…" if self.comment else "Ask anything"), self.f, rgba(self.T["ink_muted"]), al * 0.8)
        for i, l in enumerate(lines): text(img, (tx, ty + i * lh(self.f)), l, self.f, ink, al)
        if t < self.send_t + 0.3 and (t < self.done_t or int(t * 2) % 2 == 0):
            cx = tx + (tw(self.f, lines[-1]) if lines else 0) + 4 * u; cyy = ty + (len(lines) - 1 if lines else 0) * lh(self.f)
            rect(img, (cx, cyy - 4 * u, cx + 3 * u * k, cyy + asc(self.f) + 6 * u), ink, 0, al)
        bx = X + W - self.pad * 0.6 - self.btn; by = y + (self.fh - self.btn) / 2
        press = clamp((t - self.send_t) / 0.18); bs = 1 - 0.12 * math.sin(math.pi * press) if 0 < press < 1 else 1
        bfill = rgba(self.T["accent"]) if t >= self.send_t else ink
        b2 = self.btn * bs; bx2, by2 = bx + (self.btn - b2) / 2, by + (self.btn - b2) / 2
        rect(img, (bx2, by2, bx2 + b2, by2 + b2), bfill, b2 / 2, al)
        cx, cy = bx2 + b2 / 2, by2 + b2 / 2; s_ = b2 * 0.22
        line(img, [(cx, cy + s_), (cx, cy - s_)], rgba(self.T["card"]), max(2, 4 * u * k), al)
        line(img, [(cx - s_ * 0.8, cy - s_ * 0.15), (cx, cy - s_), (cx + s_ * 0.8, cy - s_ * 0.15)], rgba(self.T["card"]), max(2, 4 * u * k), al)


class Logos(Component):
    """Floating logo / wordmark cards. params: items [{path | text, strike_at (abs)?}], tilt (1.0), cues [per item]."""
    wants_panel = False
    width = (0.7, 0.86)
    def measure(self, maxw, maxh):
        p, u, k = self.p, self.u, self.k; it = p.get("items", [])
        ch = p.get("height", 130) * u * k; self.cards = []
        ff = font(self.T["font_heavy"], ch * 0.34)
        for x in it:
            if x.get("path"):
                im = Image.open(self.c.path(x["path"])).convert("RGBA"); s = (ch * 0.62) / im.height
                im = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS); cw = im.width + ch * 0.5
            else: im = None; cw = tw(ff, x.get("text", "")) + ch * 0.6
            self.cards.append({"im": im, "w": cw, "h": ch, "text": x.get("text"), "strike": x.get("strike_at")})
        self.ff = ff; self.gap = 30 * u * k
        rows, cur, cwid = [], [], 0
        for c_ in self.cards:
            if cur and cwid + self.gap + c_["w"] > maxw: rows.append(cur); cur, cwid = [], 0
            cur.append(c_); cwid += (self.gap if len(cur) > 1 else 0) + c_["w"]
        if cur: rows.append(cur)
        self.rows = rows; self.maxw = maxw
        tilts = [-3, 2.2, -1.4, 3, -2.4, 1.6]
        for i, c_ in enumerate(self.cards): c_["deg"] = tilts[i % len(tilts)] * p.get("tilt", 1.0)
        self.cue_list = self.cues(len(self.cards), first=0.0, gap=self.T["stagger"] * 1.2)
        self.strikes = [self.el.local(c_["strike"]) if c_["strike"] is not None else None for c_ in self.cards]
        self.settle_extra = 0.5
        last = max([s for s in self.strikes if s is not None] + [0]); self.cue_list_strike = last
        self.settle_extra = max(0.5, last - max(self.cue_list) + 0.5)
        return maxw, len(rows) * ch * 1.15 + (len(rows) - 1) * self.gap
    def settle_point(self): return max(max(self.cue_list), self.cue_list_strike) + 0.5
    def draw(self, img, ox, oy, t, a):
        u, k = self.u, self.k; i = 0; y = oy
        for row in self.rows:
            rw = sum(c_["w"] for c_ in row) + self.gap * (len(row) - 1); x = ox + (self.maxw - rw) / 2
            for c_ in row:
                q = clamp((t - self.cue_list[i]) / 0.26)
                if q > 0:
                    W, H = int(c_["w"]), int(c_["h"]); pad = int(24 * u)
                    lay = Image.new("RGBA", (W + pad * 2, H + pad * 2), (0, 0, 0, 0))
                    shadow(lay, (pad, pad, pad + W, pad + H), 18 * u, 14 * u, 0.28)
                    rect(lay, (pad, pad, pad + W, pad + H), rgba(self.T["card"]), 18 * u)
                    if c_["im"] is not None: comp(lay, c_["im"], (pad + (W - c_["im"].width) / 2, pad + (H - c_["im"].height) / 2))
                    else: text(lay, (pad + W / 2, pad + (H - asc(self.ff)) / 2), c_["text"], self.ff, rgba(self.T["ink"]), align="center")
                    st = self.strikes[i]
                    if st is not None and t >= st:
                        sp = ease_in_out((t - st) / 0.22)
                        A = (pad + W * 0.06, pad + H * 0.86); B = (pad + W * 0.94, pad + H * 0.14)
                        line(lay, [A, (lerp(A[0], B[0], sp), lerp(A[1], B[1], sp))], rgba(self.T["negative"]), max(3, 9 * u * k))
                    lay = rotated(lay, c_["deg"])
                    sc = lerp(0.85, 1, ease_out_back(q, 0.9))
                    if sc < 0.999: lay = lay.resize((max(1, int(lay.width * sc)), max(1, int(lay.height * sc))), Image.BICUBIC)
                    comp(img, lay, (x + c_["w"] / 2 - lay.width / 2, y + c_["h"] / 2 - lay.height / 2), a * clamp(q * 2))
                x += c_["w"] + self.gap; i += 1
            y += self.rows[0][0]["h"] * 1.15 + self.gap


class Ledger(Component):
    """Receipt-style card. params: title, stage_labels [], rows [{label, values [..one per stage], format ('$0.00'), bad ('up'|'down'), total?}],
    cues [abs time of stage 2, 3, ...]. Stage 1 shows on entrance; later stages count from the previous value."""
    wants_panel = False
    width = (0.44, 0.84)
    def measure(self, maxw, maxh):
        p, u, k = self.p, self.u, self.k; self.maxw = maxw
        self.ft = font(self.T["font_mono_bold"], 26 * u * k); self.fl = font(self.T["font_regular"], 34 * u * k)
        self.fv = font(self.T["font_mono_bold"], 40 * u * k); self.pad = 38 * u * k; self.rowh = lh(self.fv) + 26 * u * k
        rows = p.get("rows", []); self.n = max([len(r.get("values", [])) for r in rows] + [1])
        self.h_title = lh(self.ft) + 26 * u * k if p.get("title") or p.get("stage_labels") else 0
        self.fd = font(self.T["font_mono"], 24 * u * k)
        self.dl = wrap(self.fd, p.get("disclosure", ""), maxw - self.pad * 2) if p.get("disclosure") else []
        self.H = self.pad * 2 + self.h_title + self.rowh * len(rows) + sum(18 * u * k for r in rows if r.get("total")) \
            + ((16 * u * k + lh(self.fd) * len(self.dl)) if self.dl else 0)
        cs = [max(0.0, self.el.local(x)) for x in p.get("cues", [])][: self.n - 1]
        while len(cs) < self.n - 1: cs.append((cs[-1] if cs else 0.4) + 1.2)
        self.stage_t = [0.0] + cs; self.cue_list = self.stage_t; self.settle_extra = 1.2
        return maxw, self.H
    def val(self, r, t):
        vs = r.get("values", []); i = max([j for j, st in enumerate(self.stage_t) if t >= st] + [0]); i = min(i, len(vs) - 1)
        if i == 0: return vs[0], 0
        q = ease_out_cubic((t - self.stage_t[i]) / self.p.get("count_time", 0.9))
        return lerp(vs[i - 1], vs[i], q), (1 if vs[i] > vs[i - 1] else (-1 if vs[i] < vs[i - 1] else 0))
    def draw(self, img, ox, oy, t, a):
        p, u, k, W = self.p, self.u, self.k, self.maxw
        q = clamp(t / max(0.2, self.T["intro"] + 0.1)); al = a * ease_out_cubic(q); dy = (1 - ease_out_quart(q)) * 18 * u
        y0 = oy + dy
        shadow(img, (ox, y0, ox + W, y0 + self.H), 8 * u, 16 * u, 0.25 * al)
        rect(img, (ox, y0, ox + W, y0 + self.H), rgba(self.T["card"]), 6 * u, al)
        ink, mut, neg = rgba(self.T["ink"]), rgba(self.T["ink_muted"]), rgba(self.T["negative"])
        x0, x1 = ox + self.pad, ox + W - self.pad; y = y0 + self.pad
        if self.h_title:
            if p.get("title"): text(img, (x0, y), p["title"].upper(), self.ft, mut, al)
            labs = p.get("stage_labels") or []
            if labs:
                i = max([j for j, st in enumerate(self.stage_t) if t >= st] + [0]); i = min(i, len(labs) - 1)
                text(img, (x1, y), labs[i].upper(), self.ft, ink, al, align="right")
            y += lh(self.ft) + 10 * u * k
            for xx in range(int(x0), int(x1), int(14 * u)): rect(img, (xx, y, xx + 7 * u, y + 2 * u), mut, 0, al)
            y += 16 * u * k
        for r in p.get("rows", []):
            if r.get("total"):
                y += 8 * u * k; rect(img, (x0, y, x1, y + 2 * u), ink, 0, al); y += 10 * u * k
            v, d = self.val(r, t); fmt = r.get("format", "$0")
            bad = (d > 0 and r.get("bad") == "up") or (d < 0 and r.get("bad") == "down") or (v < 0)
            yy = y + (self.rowh - asc(self.fl)) / 2 - 4 * u
            text(img, (x0, yy), r.get("label", ""), self.fl, ink, al)
            text(img, (x1, y + (self.rowh - asc(self.fv)) / 2 - 4 * u), fmt_like_v(fmt, v), self.fv, neg if bad else ink, al, align="right")
            y += self.rowh
        if self.dl:
            y += 16 * u * k
            for l in self.dl: text(img, (x0, y), l, self.fd, mut, al); y += lh(self.fd)

def fmt_like_v(fmt, v):
    from mg_components import fmt_like
    s = fmt_like(fmt, abs(v)); return ("−" + s) if v < 0 else s


class Chapter(Component):
    """Numbered chapter card. params: number, title, label ('Lesson'). Cream card, bold dark sans."""
    wants_panel = False
    width = (0.5, 0.86)
    def measure(self, maxw, maxh):
        p, u, k = self.p, self.u, self.k; self.maxw = maxw
        self.fn = font(self.T["font_heavy"], 120 * u * k); self.ftl = font(self.T["font_heavy"], 52 * u * k)
        self.fl = font(self.T["font_mono_bold"], 24 * u * k); self.pad = 34 * u * k
        self.nw = tw(self.fn, str(p.get("number", 1))) + 30 * u * k
        self.tl = wrap(self.ftl, p.get("title", ""), maxw - self.pad * 2 - self.nw)
        self.cw = min(maxw, self.pad * 2 + self.nw + max(tw(self.ftl, l) for l in self.tl))
        self.H = self.pad * 2 + max(asc(self.fn), lh(self.ftl) * len(self.tl) + (lh(self.fl) + 6 * u * k if p.get("label") else 0))
        self.cue_list = [0.0, self.T["stagger"]]; self.settle_extra = 0.5
        return self.cw, self.H
    def draw(self, img, ox, oy, t, a):
        p, u, k = self.p, self.u, self.k
        q = clamp(t / max(0.2, self.T["intro"] + 0.05)); al = a * clamp(q * 1.8)
        sc = lerp(0.92, 1, ease_out_quart(q)); W, H = self.cw * sc, self.H * sc; X, Y = ox + (self.cw - W) / 2, oy + (self.H - H) / 2
        shadow(img, (X, Y, X + W, Y + H), 6 * u, 14 * u, 0.25 * al); rect(img, (X, Y, X + W, Y + H), rgba(self.T["card"]), 6 * u, al)
        ink = rgba(self.T["ink"])
        scale_in(img, (ox + self.pad, oy + (self.H - asc(self.fn)) / 2), str(p.get("number", 1)), self.fn, ink, clamp((t - 0.05) / 0.3), a)
        ty = oy + (self.H - lh(self.ftl) * len(self.tl) - (lh(self.fl) + 6 * u * k if p.get("label") else 0)) / 2
        if p.get("label"):
            text(img, (ox + self.pad + self.nw, ty), p["label"].upper(), self.fl, rgba(self.T["ink_muted"]), al * clamp((t - 0.1) / 0.3)); ty += lh(self.fl) + 6 * u * k
        for l in self.tl:
            scale_in(img, (ox + self.pad + self.nw, ty), l, self.ftl, ink, clamp((t - self.cue_list[1]) / 0.3), a); ty += lh(self.ftl)


class Chat(Component):
    """Conversation bubbles. params: messages [{from: 'user'|'ai', text, at (abs)}], typing (true: dots before ai replies)."""
    wants_panel = False
    width = (0.5, 0.86)
    simulated = True
    def measure(self, maxw, maxh):
        u, k = self.u, self.k; self.maxw = maxw
        self.f = font(self.T["font_regular"], 42 * u * k); self.pad = 26 * u * k; self.gap = 18 * u * k
        self.msgs = []
        for m in self.p.get("messages", []):
            ls = wrap(self.f, m.get("text", ""), maxw * 0.74 - self.pad * 2)
            w = max(tw(self.f, l) for l in ls) + self.pad * 2; h = lh(self.f) * len(ls) + self.pad * 1.6
            self.msgs.append((m, ls, w, h))
        cs = [self.el.local(m["at"]) if m.get("at") is not None else None for m, *_ in self.msgs]
        dflt = self.cues(len(self.msgs), first=0.1, gap=0.9)
        self.cue_list = [c if c is not None else dflt[i] for i, c in enumerate(cs)]; self.settle_extra = 0.6
        return maxw, sum(h for *_, h in self.msgs) + self.gap * (len(self.msgs) - 1)
    def draw(self, img, ox, oy, t, a):
        u, k = self.u, self.k; y = oy
        for i, (m, ls, w, h) in enumerate(self.msgs):
            c0 = self.cue_list[i]; user = m.get("from", "user") == "user"
            x = ox + self.maxw - w if user else ox
            fill = rgba(self.T["card"]) if user else rgba(self.T["ink"] if self.T.get("_surface") != "light" else self.T["ink"])
            tc = rgba(self.T["ink"]) if user else rgba(self.T["card"])
            if not user and self.p.get("typing", True) and c0 - 0.6 <= t < c0:
                dw = 110 * u * k; rect(img, (x, y, x + dw, y + lh(self.f) + self.pad * 1.6), fill, 22 * u * k, a)
                for d in range(3):
                    ph = 0.45 + 0.55 * (0.5 + 0.5 * math.sin((t * 6) - d * 0.9))
                    cx = x + dw * (0.3 + d * 0.2); cy = y + (lh(self.f) + self.pad * 1.6) / 2; r = 6 * u * k
                    rect(img, (cx - r, cy - r, cx + r, cy + r), tc, r, a * ph)
            q = clamp((t - c0) / 0.25)
            if q > 0:
                dy = (1 - ease_out_quart(q)) * 16 * u
                rect(img, (x, y + dy, x + w, y + h + dy), fill, 22 * u * k, a * q)
                for j, l in enumerate(ls): text(img, (x + self.pad, y + dy + self.pad * 0.8 + j * lh(self.f)), l, self.f, tc, a * q)
            y += h + self.gap


class FollowCard(Component):
    """Profile card. params: name, handle, avatar (path)?, follow_at (abs), labels ['Follow', 'Following']."""
    wants_panel = False
    width = (0.42, 0.8)
    simulated = True
    def measure(self, maxw, maxh):
        p, u, k = self.p, self.u, self.k; self.maxw = maxw
        self.fn = font(self.T["font_bold"], 40 * u * k); self.fh = font(self.T["font_regular"], 30 * u * k); self.fb = font(self.T["font_bold"], 30 * u * k)
        self.av = 120 * u * k; self.pad = 30 * u * k
        self.H = self.pad * 2 + self.av; self.av_im = None
        if p.get("avatar"):
            im = Image.open(self.c.path(p["avatar"])).convert("RGBA"); s = int(self.av)
            im = im.resize((s, int(im.height * s / im.width)), Image.LANCZOS).crop((0, 0, s, s))
            m = Image.new("L", (s, s), 0); ImageDraw.Draw(m).ellipse((0, 0, s - 1, s - 1), fill=255); im.putalpha(m); self.av_im = im
        self.ft = self.el.local(p["follow_at"]) if p.get("follow_at") is not None else 0.9
        self.cue_list = [0.0, self.ft]; self.settle_extra = 0.5
        return maxw, self.H
    def draw(self, img, ox, oy, t, a):
        p, u, k, W = self.p, self.u, self.k, self.maxw
        q = clamp(t / max(0.2, self.T["intro"] + 0.05)); al = a * clamp(q * 1.8); dy = (1 - ease_out_quart(q)) * 16 * u
        y = oy + dy
        shadow(img, (ox, y, ox + W, y + self.H), 20 * u, 14 * u, 0.25 * al); rect(img, (ox, y, ox + W, y + self.H), rgba(self.T["card"]), 20 * u, al)
        ax, ay = ox + self.pad, y + self.pad
        if self.av_im is not None: comp(img, self.av_im, (ax, ay), al)
        else:
            rect(img, (ax, ay, ax + self.av, ay + self.av), rgba(self.T["neutral"]), self.av / 2, al)
            ini = "".join(w[0] for w in p.get("name", "?").split()[:2]).upper()
            fi = font(self.T["font_bold"], self.av * 0.38); text(img, (ax + self.av / 2, ay + (self.av - asc(fi)) / 2), ini, fi, rgba(self.T["card"]), al, align="center")
        tx = ax + self.av + 24 * u * k
        text(img, (tx, ay + 8 * u * k), p.get("name", ""), self.fn, rgba(self.T["ink"]), al)
        text(img, (tx, ay + 8 * u * k + lh(self.fn)), p.get("handle", ""), self.fh, rgba(self.T["ink_muted"]), al)
        labs = p.get("labels", ["Follow", "Following"]); on = t >= self.ft
        lab = labs[1] if on else labs[0]; bw = max(tw(self.fb, labs[0]), tw(self.fb, labs[1])) + 56 * u * k; bh = lh(self.fb) + 26 * u * k
        bx = ox + W - self.pad - bw; by = y + (self.H - bh) / 2
        pr = clamp((t - self.ft) / 0.2); s_ = 1 - 0.1 * math.sin(math.pi * pr) if 0 < pr < 1 else 1
        w2, h2 = bw * s_, bh * s_; X, Y = bx + (bw - w2) / 2, by + (bh - h2) / 2
        if on: rect(img, (X, Y, X + w2, Y + h2), (0, 0, 0, 0), h2 / 2, al, outline=rgba(self.T["ink"]), width=max(2, 3 * u * k))
        else: rect(img, (X, Y, X + w2, Y + h2), rgba(self.T["ink"]), h2 / 2, al)
        text(img, (bx + bw / 2, by + (bh - asc(self.fb)) / 2 - 2 * u), lab, self.fb, rgba(self.T["ink"] if on else self.T["card"]), al, align="center")


class Collage(Component):
    """Mixed-media collage of the creator's images (3-7). params: images [paths], mosaic (bool: full-frame grid), cues."""
    wants_panel = False
    width = (0.42, 0.86)
    full_width = (0.9, 0.9)
    def measure(self, maxw, maxh):
        p, u = self.p, self.u; paths = p.get("images", []); n = max(1, len(paths)); self.maxw = maxw
        ims = [Image.open(self.c.path(x)).convert("RGBA") for x in paths]
        self.tiles = []
        if p.get("mosaic"):
            ar = maxw / max(1, maxh); cols = max(1, round(math.sqrt(n * ar))); rows = math.ceil(n / cols); g = 8 * u
            tw_, th_ = (maxw - g * (cols - 1)) / cols, (maxh - g * (rows - 1)) / rows
            for i, im in enumerate(ims):
                s = max(tw_ / im.width, th_ / im.height); im2 = im.resize((int(im.width * s) + 1, int(im.height * s) + 1), Image.LANCZOS)
                l = (im2.width - tw_) / 2; tp = (im2.height - th_) / 2
                self.tiles.append((im2.crop((int(l), int(tp), int(l + tw_), int(tp + th_))), (i % cols) * (tw_ + g), (i // cols) * (th_ + g), 0))
            self.H = maxh
        else:
            H = min(maxh * 0.62, maxw / max(2.2, n * 0.62)); sizes = [1.0, 0.82, 0.92, 0.76, 0.88, 0.8, 0.95]
            degs = [-4, 3, -2, 5, -3, 2.5, -1.5]; offs = [0.08, -0.06, 0.12, -0.02, 0.1, -0.08, 0.04]
            frs = []
            for i, im in enumerate(ims):
                h = H * sizes[i % 7]; s = h / im.height; im2 = im.resize((max(1, int(im.width * s)), max(1, int(h))), Image.LANCZOS)
                b = int(8 * u); fr = Image.new("RGBA", (im2.width + b * 2, im2.height + b * 2), rgba(self.T["card"])); fr.alpha_composite(im2, (b, b))
                frs.append((fr, h))
            # spread centres so the first and last cards sit inside the area (rotation margin included); overlap is intended
            m = 0.06 * H; first, last = frs[0][0].width / 2 + m, maxw - frs[-1][0].width / 2 - m
            for i, (fr, h) in enumerate(frs):
                cx = lerp(first, last, i / (n - 1)) if n > 1 else maxw / 2
                self.tiles.append((fr, cx - fr.width / 2, maxh * 0.05 + H * offs[i % 7] + (H - h) / 2, degs[i % 7]))
            self.H = H * 1.35
        self.cue_list = self.cues(len(self.tiles), first=0.0, gap=self.p.get("stagger", 0.09)); self.settle_extra = 0.5
        return maxw, self.H
    def draw(self, img, ox, oy, t, a):
        for i, (im, x, y, deg) in enumerate(self.tiles):
            q = clamp((t - self.cue_list[i]) / 0.3)
            if q <= 0: continue
            lay = rotated(im, deg); sc = lerp(0.9, 1, ease_out_quart(q))
            if sc < 0.999: lay = lay.resize((max(1, int(lay.width * sc)), max(1, int(lay.height * sc))), Image.BICUBIC)
            cx, cy = ox + x + im.width / 2, oy + y + im.height / 2 + (1 - ease_out_quart(q)) * 14 * self.u
            if deg: shadow(img, (cx - lay.width / 2 + 10 * self.u, cy - lay.height / 2 + 10 * self.u, cx + lay.width / 2 - 10 * self.u, cy + lay.height / 2 - 10 * self.u), 6 * self.u, 12 * self.u, 0.3 * a * q)
            comp(img, lay, (cx - lay.width / 2, cy - lay.height / 2), a * clamp(q * 2))


class Screenshot(ImageCard):
    """A real screenshot in a minimal window frame. params: path, caption, crop [x0, y0, x1, y1] fractions, window (true)."""
    def measure(self, maxw, maxh):
        p = self.p
        if p.get("crop"):
            im = Image.open(self.c.path(p["path"])); w, h = im.size; x0, y0, x1, y1 = p["crop"]
            tmp = os.path.join(os.path.dirname(self.c.path(p["path"])), f".crop_{os.path.basename(p['path'])}.png")
            im.crop((int(x0 * w), int(y0 * h), int(x1 * w), int(y1 * h))).save(tmp); p = dict(p); p["path"] = tmp; self.p = p
        self.bar = int(34 * self.u * self.k) if self.p.get("window", True) else 0
        w, h = super().measure(maxw, maxh - self.bar)
        return w, h + self.bar
    def draw(self, img, ox, oy, t, a):
        if self.bar:
            q = clamp(t / max(0.2, self.el.intro)); al = a * ease_out_cubic(q); dy = (1 - ease_out_cubic(q)) * 20 * self.u
            W = self.im.width
            rect(img, (ox, oy + dy, ox + W, oy + dy + self.bar + self.r), rgba(self.T["card"]), self.r, al)
            for d in range(3):
                r = 6 * self.u * self.k; cx = ox + 22 * self.u * self.k + d * 20 * self.u * self.k; cy = oy + dy + self.bar / 2
                rect(img, (cx - r, cy - r, cx + r, cy + r), rgba(self.T["neutral"]), r, al)
        super().draw(img, ox, oy + self.bar, t, a)


class InsetVideo(Component):
    """Video-within-video. params: path, label, start_in (s into the inset clip), width (fraction), position via scene.
    The renderer overlays the clip inside self.video_rect; this component draws the frame and label."""
    wants_panel = False
    width = (0.34, 0.56)
    def measure(self, maxw, maxh):
        p, u, k = self.p, self.u, self.k
        info = probe(self.c.path(p["path"])); self.info = info
        lab_f = font(self.T["font_mono_bold"], 24 * u * k); self.lab_f = lab_f
        lab_h = (lh(lab_f) + 22 * u * k) if p.get("label") else 0
        b = 8 * u * k; s = min((maxw - 2 * b) / info["width"], (min(maxh, self.c.H * 0.55 * SS) - 2 * b - lab_h) / info["height"])
        vw, vh = int(info["width"] * s / SS) // 2 * 2, int(info["height"] * s / SS) // 2 * 2
        self.b = b; self.vw, self.vh = vw, vh; self.lab_h = lab_h
        self.cue_list = [0.0]; self.settle_extra = 0.4
        return vw * SS + 2 * b, vh * SS + 2 * b + lab_h
    def draw(self, img, ox, oy, t, a):
        u, k = self.u, self.k; al = a * clamp(t / 0.2)
        self.video_rect = ((ox + self.b) / SS, (oy + self.b) / SS, self.vw, self.vh)
        W, H = self.vw * SS + 2 * self.b, self.vh * SS + 2 * self.b
        shadow(img, (ox, oy, ox + W, oy + H), 10 * u, 16 * u, 0.3 * al)
        rect(img, (ox, oy, ox + W, oy + H), rgba(self.T["card"]), 10 * u, al)
        if self.p.get("label"):
            l = self.p["label"]; lw = tw(self.lab_f, l) + 28 * u * k; ly = oy + H + 10 * u * k
            rect(img, (ox, ly, ox + lw, ly + self.lab_h - 10 * u * k), rgba(self.T["ink"]), 6 * u, al)
            text(img, (ox + 14 * u * k, ly + (self.lab_h - 10 * u * k - asc(self.lab_f)) / 2), l, self.lab_f, rgba(self.T["card"]), al)


COMPONENTS.update({
    "editorial_word": EditorialWord, "mixed_type": EditorialWord, "interruption": Interruption, "prompt_bar": PromptBar,
    "logos": Logos, "ledger": Ledger, "chapter": Chapter, "chat": Chat, "follow_card": FollowCard,
    "collage": Collage, "mosaic": Collage, "screenshot": Screenshot, "inset_video": InsetVideo,
})
SIMULATED = {"prompt_bar", "chat", "follow_card"}
