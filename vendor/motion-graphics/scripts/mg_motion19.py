"""Caption-timed Renom graphics, using only bundled fonts and vector primitives."""
import math
import re

from PIL import Image, ImageDraw
from mg_components import COMPONENTS, Component
from mg_core import (clamp, comp, fit_font, font, lerp, lh, line, masked,
                     rect, rgba, text, tw)
from mg_social import tracked


class Motion19(Component):
    """A glass readout, spoken step or topic. Never animate a value through
    invented intermediate figures, even on the first frame of a reveal."""
    width = (0.38, 0.78)
    keep_split_safe = True
    settle_extra = 0.62

    def measure(self, maxw, maxh):
        u = self.u * self.k
        self.kind = self.p["kind"]
        self.label = self.p["label"].upper()
        self.gutter = 108 * u if self.kind == "step" else 0
        room = maxw - self.gutter
        self.small, _ = fit_font("Inter-SemiBold.otf", 31 * u, self.label, room, 1, min_size=1)
        self.top = lh(self.small) + 10 * u if self.label else 0
        # Keep currencies, signs, qualifiers and units together.
        metric = self.kind == "metric"
        self.title, self.rows = fit_font("InterDisplay-Bold.otf" if metric else "PlayfairDisplay-Medium.ttf",
                                         (98 if metric else 73) * u, self.p["text"], room, 1 if metric else 2, min_size=1)
        self.leading = lh(self.title) * 0.94
        self.cue_list = [0.0, 0.10]
        self.w = min(room, max(270 * u, tw(self.small, self.label), *(tw(self.title, row) for row in self.rows)))
        self.h = self.top + len(self.rows) * self.leading
        return self.w + self.gutter, self.h + (22 * u if self.kind == "topic" else 0)

    def draw(self, img, ox, oy, t, a):
        u = self.u * self.k
        gold = self.col("accent")
        x = ox + self.gutter
        y = oy + (1 - self.el.pin(t)) * 16 * self.u
        if self.label:
            text(img, (x, y), self.label, self.small, gold, a * self.el.pin(t))
        for i, row in enumerate(self.rows):
            masked(img, (x, y + self.top + i * self.leading), row, self.title, self.col("text"),
                   clamp((t - 0.10 - i * 0.07) / 0.42), a, rise=0.52)

        p = self.el.pin(t, 0.18, 0.48)
        if self.kind == "step":
            cy = y + self.h * 0.5
            rect(img, (ox, cy - 37*u, ox + 74*u, cy + 37*u), gold, 37*u, a * self.el.pin(t))
            start, bend, end = (ox + 19*u, cy), (ox + 32*u, cy + 13*u), (ox + 56*u, cy - 13*u)
            points = [start] if p < 0.35 else [start, bend]
            f = p / 0.35 if p < 0.35 else (p - 0.35) / 0.65
            points.append(tuple(lerp(v, w, f) for v, w in zip(points[-1], bend if p < 0.35 else end)))
            line(img, points, self.col("panel"), max(1, 7*u), a * clamp(p * 5))
        elif self.kind == "topic":
            line(img, [(x, y + self.h + 15*u), (x + self.w * 0.34 * p, y + self.h + 15*u)],
                 gold, max(1, 5*u), a * p)


class Motion19Story(Component):
    """Outreach scenes share a 540-unit grid. Source marks drive every reveal."""
    width = (.32, .69)
    keep_split_safe = True
    settle_extra = .8

    def first_reveal(self):
        # The header appears at entry, before any secondary highlights.
        return 0.

    def last_cue(self):
        # Both line labels appear with the bars. Only their emphasis changes.
        return .38 if self.kind == "hook" else super().last_cue()

    def words_on_screen(self):
        return super().words_on_screen() + (4 if self.kind == "hook" else 0)

    def measure(self, maxw, maxh):
        self.kind = self.p["kind"]
        self.prefer_left = self.kind != "inbox"
        self.parts = self.p["text"].splitlines()
        self.label = self.p["label"]
        count = len(self.parts) if self.kind in ("checklist", "messages") else 2
        self.cue_list = self.cues(count, first=0) if self.p.get("cues") else [0.]
        height = {"hook": 496, "messages": 456, "inbox": 484,
                  "checklist": 248 + 103 * count}.get(self.kind, 450)
        self.unit = min(maxw / 540, maxh / height)
        self.backing = None
        return self.unit * 540, self.unit * height

    def draw_panel(self, img, alpha):
        # Keep lettering legible on windows and other bright footage.
        if self.backing is None:
            w, h = img.size
            self.backing = Image.new("RGBA", (w, h))
            rect(self.backing, (0, 0, w, h), rgba("#0C302B", 223), self.unit * 34,
                 outline=rgba("#C6E2D6", 68), width=max(1, self.unit * 2))
            gradient = Image.linear_gradient("L").rotate(90).resize((w, h))
            if self.el.x > self.c.W / 2:
                gradient = gradient.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            shade = Image.new("RGBA", (w, h), rgba("#051F1D"))
            shade.putalpha(gradient.point(lambda v: int(v * .55)))
            shade.putalpha(Image.composite(shade.getchannel("A"), Image.new("L", (w, h)), self.backing.getchannel("A")))
            comp(self.backing, shade, (0, 0))
        comp(img, self.backing, (0, 0), alpha)

    def frame_key(self, t):
        # A checklist can sit still for several seconds between spoken words.
        marks = [0, *self.cue_list]
        if any(0 <= t - mark < self.settle_extra for mark in marks):
            return None
        return sum(t >= mark for mark in marks)

    def draw(self, img, ox, oy, t, a):
        if t <= 0 or a <= 0:
            return
        u = self.unit
        self.gold, self.ivory = self.col("accent"), self.col("text")
        a *= self.el.pin(t)
        oy += (1 - self.el.pin(t)) * 20 * u
        if self.kind in ("hook", "messages"):
            line(img, [(ox+x*u, oy+y*u) for x, y in ((0, 20), (47, 4), (35, 50), (21, 29),
                                                      (47, 4), (14, 25), (0, 20))], self.gold, 3*u, a)
            tracked(img, (ox+73*u, oy+7*u), self.label, font("Inter-SemiBold.otf", 29*u), self.gold, 4*u, a)
        if self.kind == "hook":
            self._title(img, ox, oy+56*u, self.parts, 94, t, a)
            self._lines(img, ox, oy+350*u, t, a)
        elif self.kind == "messages":
            self._messages(img, ox, oy+80*u, t, a)
        elif self.kind == "inbox":
            self._inbox(img, ox, oy, t, a)
        elif self.kind == "checklist":
            self._title(img, ox, oy-14*u, self.label.splitlines(), 94, t, a)
            self._checklist(img, ox, oy+252*u, t, a)
        else:
            self._symbol(img, ox+270*u, oy+116*u, t, a)
            self._title(img, ox+270*u, oy+225*u, self.parts, 78, t, a, center=True)
            if self.kind == "door":
                p = self.el.pin(t, .24, .52)
                line(img, [(ox+20*u, oy+440*u), (ox+(20+500*p)*u, oy+434*u)], self.gold, 4*u, a*p)

    def _title(self, img, x, y, rows, size, t, a, center=False):
        u = self.unit
        for i, row in enumerate(rows):
            face = "PlayfairDisplay-Italic.ttf" if i else "PlayfairDisplay-Medium.ttf"
            f, _ = fit_font(face, size*u, row, 525*u, 1, min_size=1)
            masked(img, (x, y+size*1.12*u*i), row, f, self.gold if i else self.ivory,
                   clamp((t-.09*i)/.43), a, align="center" if center else "left", rise=.45)

    def _lines(self, img, x, y, t, a):
        u = self.unit
        first, last = self.cue_list
        for i, length in enumerate((266, 463, 398, 194)):
            yy = y + i*39*u
            p = self.el.pin(t, .2+.06*i, .36)
            line(img, [(x, yy), (x+length*u*p, yy)], rgba("#9EBEB2"), 11*u, a*p*.6)
            if i not in (0, 3):
                continue
            highlight = self.el.pin(t, last if i else first, .27)
            if i == 0:
                highlight *= 1 - self.el.pin(t, last, .17)
            line(img, [(x, yy), (x+length*u*highlight, yy)], self.gold, 11*u, a*highlight)
            text(img, (x+(length+26)*u, yy-24*u), "Last line" if i else "First line",
                 font("Inter-SemiBold.otf", 38*u), self.gold if highlight else rgba("#B4CDC5"), a*p)

    def _messages(self, img, x, y, t, a):
        u = self.unit
        for i, question in enumerate(self.parts):
            p = self.el.pin(t, self.cue_list[i], .36)
            if p <= 0:
                continue
            yy = y + (193*i + 22*(1-p))*u
            rect(img, (x, yy, x+540*u, yy+169*u), rgba("#20453F", 218), 32*u, a*p,
                 outline=rgba("#AECBC1", 150), width=max(1, 2*u))
            f, rows = fit_font("Inter-SemiBold.otf", 43*u, question, 483*u, 2, min_size=1)
            yy += (169*u - lh(f)*len(rows)) / 2
            for row in rows:
                xx = x+28*u
                for token in row.split():
                    accent = re.fullmatch(r"(?:\d+|minutes?|quick|call|coffee|meeting|chat)\??", token, re.I)
                    text(img, (xx, yy), token, f, self.gold if accent else self.ivory, a*p)
                    xx += tw(f, token+" ")
                yy += lh(f)

    def _inbox(self, img, x, y, t, a):
        u = self.unit
        tracked(img, (x+145*u, y), self.label, font("Inter-SemiBold.otf", 29*u), self.gold, 4*u, a)
        p = self.el.pin(t, .12, .55)
        paper = y+(210-114*p)*u
        rect(img, (x+42*u, y+248*u, x+498*u, y+466*u), rgba("#437164"), 8*u, a)
        rect(img, (x+68*u, paper, x+472*u, paper+242*u), self.ivory, 18*u, a)
        for i, row in enumerate(self.parts):
            f, _ = fit_font("Inter-Regular.otf" if i else "Inter-Bold.otf", (34 if i else 48)*u, row, 355*u, 1, min_size=1)
            text(img, (x+270*u, paper+(34+72*i)*u), row, f, rgba("#102B24"), a, align="center")
        line(img, [(x+114*u, paper+178*u), (x+426*u, paper+178*u)], rgba("#BCBEB0"), 4*u, a)
        face = Image.new("RGBA", img.size)
        points = [(x+xx*u, y+yy*u) for xx, yy in ((42, 248), (270, 347), (498, 248), (498, 466), (42, 466))]
        ImageDraw.Draw(face).polygon(points, fill=rgba("#27564A"))
        line(face, points + [points[0]], rgba("#789F90"), 2*u)
        for corner in points[3:]:
            line(face, [corner, points[1]], rgba("#527E70"), 2*u)
        comp(img, face, (0, 0), a)

    def _checklist(self, img, x, y, t, a):
        u = self.unit
        for i, row in enumerate(self.parts):
            yy = y + (40+103*i)*u
            reveal = self.el.pin(t, self.cue_list[0]-.36+.08*i, .32)
            tick = self.el.pin(t, self.cue_list[i], .32)
            box = (x, yy-23*u, x+46*u, yy+23*u)
            rect(img, box, (0,0,0,0), 23*u, a*reveal, outline=rgba("#A8C9C0"), width=max(1, 2*u))
            rect(img, box, self.gold, 23*u, a*tick)
            line(img, [(x+12*u, yy), (x+20*u, yy+8*u), (x+(20+15*tick)*u, yy+(8-17*tick)*u)],
                 rgba("#12332C"), 5*u, a*tick)
            f, _ = fit_font("Inter-SemiBold.otf", 44*u, row, 463*u, 1, min_size=1)
            text(img, (x+72*u, yy-lh(f)/2), row, f, self.ivory if tick else rgba("#B4CDC5"), a*reveal)
            if i+1 < len(self.parts):
                line(img, [(x, yy+53*u), (x+526*u, yy+53*u)], rgba("#ADCBC1"), 2*u, a*reveal*.4)

    def _symbol(self, img, x, y, t, a):
        u = self.unit
        p = self.el.pin(t, .13, .47)

        def stroke(points, color=self.gold, width=4):
            line(img, [(x+dx*u, y+dy*u) for dx, dy in points], color, width*u, a)

        if self.kind == "calendar":
            rect(img, (x-84*u, y-72*u, x+84*u, y+80*u), (0, 0, 0, 0), 16*u, a,
                 outline=self.ivory, width=max(1, 5*u))
            stroke([(-84,-29), (84,-29)], self.ivory)
            for dx in (-46, 46):
                stroke([(dx,-92), (dx,-58)], self.ivory, 6)
            for dx in (-44, 0, 44):
                for dy in (0, 41):
                    rect(img, (x+(dx-9)*u, y+(dy-9)*u, x+(dx+9)*u, y+(dy+9)*u), self.ivory, 5*u, a)
            stroke([(-105,102), (-105+210*p,102-204*p)], rgba("#12352B"), 19)
            stroke([(-105,102), (-105+210*p,102-204*p)], rgba("#E9A788"), 8)
        elif self.kind == "curiosity":
            angle = math.pi/4
            arc = [(64*math.cos(angle-i*math.pi/32), 64*math.sin(angle-i*math.pi/32)-20) for i in range(49)]
            stroke([(31,63), *arc, (-31,63), (31,63)])
            stroke([(-31,78), (31,78)])
            stroke([(-19,93), (19,93)])
            stroke([(-13,63), (-24,-18), (0,4), (24,-18), (13,63)])
            for i in range(-3, 4):
                angle = i*math.pi/6
                stroke([(r*math.sin(angle), -20-r*math.cos(angle)) for r in (76, 76+20*p)])
        else:
            stroke([(-112,85), (-62,85), (-62,-84), (64,-84), (64,85), (112,85)])
            edge = -62+42*p
            stroke([(-62,-84), (edge,-84-20*p), (edge,85+20*p), (-62,85)])
            stroke([(edge-14,5), (edge-13,5)], width=9)
            for dy in (-42, 0, 42):
                stroke([(78,dy*.6), (78+35*p,dy)])
            for cx, cy, length in [(12,-4,19), (32,-28,8)]:
                stroke([(cx,cy-length*p), (cx,cy+length*p)])
                stroke([(cx-length*p,cy), (cx+length*p,cy)])


COMPONENTS.update(motion19=Motion19, motion19_story=Motion19Story)
