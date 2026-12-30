#!/usr/bin/env python3
"""
mograph.py - Renom motion graphics engine (Python + Pillow + ffmpeg; no outside APIs).

  check   SPEC                         validate: timing, layout, faces, captions, financial accuracy (exit 1 on errors)
  stills  SPEC --at 3.2,8.5 [--out D]  composited preview frames + contact sheet (output-timeline seconds)
  render  SPEC [--draft] [--force]     render final MP4 + <output>.edl.json + QC report and contact sheet
  qc      SPEC                         re-run QC on an existing render

The spec is a list of scenes (narrative beats) in SOURCE seconds. Cuts (pauses, false starts) are applied first and
every time is mapped onto the output timeline automatically. See references/spec.md.
"""
import argparse, json, math, os, re, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw
from mg_core import *
from mg_components import *
import mg_editorial
import mg_social
import mg_motion19
from mg_editorial import SIMULATED

VERSION = "2.0"

# ============================================================================ context
class Ctx:
    def __init__(self, spec, info, tm, faces, draft=False):
        self.spec, self.info, self.tm, self.faces = spec, info, tm, faces
        fmt = spec.get("format") or {}
        if fmt.get("width") and fmt.get("height"): W, H = int(fmt["width"]), int(fmt["height"])
        elif fmt.get("aspect") == "9:16": W, H = 1080, 1920
        elif fmt.get("aspect") == "1:1": W, H = 1080, 1080
        elif fmt.get("aspect") == "16:9": W, H = 1920, 1080
        elif fmt.get("aspect") == "4:5": W, H = 1080, 1350
        else: W, H = info["width"], info["height"]
        s = 0.5 if draft else 1.0
        self.W, self.H = int(W * s) // 2 * 2, int(H * s) // 2 * 2
        self.fps = float(fmt.get("fps") or info["fps"]); self.duration = tm.duration
        self.u = min(self.W, self.H) / 1080.0; self.vertical = self.H > self.W * 1.2
        self.tk = tokens_for(spec.get("style"), spec.get("brand")); self.base_dir = spec["_base_dir"]
        self.safe = {"l": .06, "r": .13, "t": .09, "b": .20} if self.vertical else {"l": .05, "r": .05, "t": .06, "b": .07}
        self.caption_band = None; self.occupied = []; self.segments = []; self.issues = []; self.scenes = []
        cv = spec.get("canvas"); cv = {} if cv is True else cv
        self.canvas = dict(cv) if isinstance(cv, dict) else None   # grid_stack board (references/style-social-reels.md)

    def scene_at_out(self, t, key=None):
        for s in self.scenes:
            if s.get("_transition"): continue
            if self.tm.out(s["start"]) <= t < self.tm.out(s["end"]) and (key is None or s.get(key) is not None): return s
        return None
    def canvas_mode_at(self, t):
        s = self.scene_at_out(t, "canvas_mode")
        return (s or {}).get("canvas_mode") or (self.canvas or {}).get("mode", "light")
    def card_rect(self, scene):
        cv = self.canvas or {}; ar = cv.get("aspect", 16 / 9)
        if isinstance(ar, str): a_, b_ = ar.split(":"); ar = float(a_) / float(b_)
        w = self.W * float((scene or {}).get("card_width", cv.get("width", 0.86))); h = w / ar
        cy = float((scene or {}).get("card_y", cv.get("y", 0.40))) * self.H
        w, h = int(w) // 2 * 2, int(h) // 2 * 2
        return (int((self.W - w) / 2) // 2 * 2, int(clamp(cy - h / 2, 0, self.H - h)) // 2 * 2, w, h)

    def issue(self, sev, msg, scene=None):
        self.issues.append({"severity": sev, "scene": scene, "message": msg})
    def path(self, p):
        if not p: return None
        return p if os.path.isabs(p) else os.path.join(self.base_dir, p)
    def safe_box(self):
        return (self.W * self.safe["l"], self.H * self.safe["t"], self.W * (1 - self.safe["r"]), self.H * (1 - self.safe["b"]))
    def place(self, w, h, position, offset=(0, 0)):
        L, T, R, B = self.safe_box()
        if isinstance(position, (list, tuple)):
            return position[0] * self.W - w / 2 + offset[0] * self.u, position[1] * self.H - h / 2 + offset[1] * self.u
        pos = (position or "center").lower()
        x = L if "left" in pos else (R - w if "right" in pos else (L + R - w) / 2)
        y = T if pos.startswith("top") else (B - h if pos.startswith("bottom") else (self.H - h) / 2)
        if pos == "upper": y = T + (self.H * 0.06 if self.vertical else 0)
        if pos == "lower": y = self.H * 0.58 - h / 2
        if pos == "above-captions" and self.caption_band: y = self.caption_band[1] - h - 24 * self.u
        return x + offset[0] * self.u, y + offset[1] * self.u

    # ---- base-video geometry
    def seg_at(self, t):
        for s in self.segments:
            if s["a"] - 1e-6 <= t < s["b"] + 1e-6: return s
        return self.segments[-1] if self.segments else None
    def face_box_out(self, a, b):
        if not self.faces: return None
        fb = self.faces.union(self.tm.src(a), self.tm.src(max(a, b - 0.01)))
        seg = self.seg_at((a + b) / 2)
        return map_box(seg, fb, self.info) if (fb and seg) else None
    def split_area(self, scene, part="graphic"):
        """Half-frame rect (x, y, w, h) for the graphic (default) or the speaker in a split_screen scene."""
        # the rect returned is the half OPPOSITE `side`: the graphic sits opposite the speaker (speaker_side)
        side = scene.get("speaker_side") or ("bottom" if self.vertical else "left")
        if side not in ("left", "right", "top", "bottom"): side = "bottom" if self.vertical else "left"
        if part == "speaker": side = {"left": "right", "right": "left", "top": "bottom", "bottom": "top"}[side]
        if side in ("left", "right"):
            hw = self.W // 2; return ((hw if side == "left" else 0), 0, hw, self.H)
        hh = self.H // 2; return (0, (hh if side == "bottom" else 0), self.W, hh)
    def place_overlay(self, el, position, offset):
        a, b = el.start, el.start + el.dur
        if position and position != "auto":
            return self.place(el.w, el.h, position, offset)
        cands = (["upper", "above-captions", "center", "top"] if self.vertical else
                 ["center-right", "center-left", "top-right", "top-left", "upper", "lower"])
        if not self.vertical and getattr(el.comp, "prefer_left", False):
            cands = ["top-left", "top-right", "center-left", "center-right"]
        face = self.face_box_out(a, b)
        best = None
        for i, c in enumerate(cands):
            x, y = self.place(el.w, el.h, c, offset)
            bx = (x, y, x + el.w, y + el.h)
            L, T, R, B = self.safe_box()
            score = i * 0.01
            if face: score += 10 * inter(bx, expand(face, 0.08 * self.W)) / max(1, area(face))
            if self.caption_band: score += 5 * inter(bx, self.caption_band) / max(1, el.w * el.h)
            for (oa, ob, obx) in self.occupied:
                if min(b, ob) - max(a, oa) > 0: score += 3 * inter(bx, obx) / max(1, el.w * el.h)
            if bx[0] < L - 1 or bx[2] > R + 1 or bx[1] < T - 1 or bx[3] > B + 1: score += 2
            if best is None or score < best[0]: best = (score, x, y, c)
        el.auto_position = best[3]
        return best[1], best[2]

def inter(a, b):
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
def area(b): return max(0, b[2] - b[0]) * max(0, b[3] - b[1])
def expand(b, m): return (b[0] - m, b[1] - m, b[2] + m, b[3] + m)

def map_box(seg, nb, info):
    """Normalised source box -> output pixel box through a segment's crop/scale/dest."""
    sw, sh = info["width"], info["height"]
    x0, y0, x1, y1 = nb[0] * sw, nb[1] * sh, (nb[0] + nb[2]) * sw, (nb[1] + nb[3]) * sh
    cx, cy, cw, ch = seg_crop(seg, 1.0)
    dx, dy, dw, dh = seg["dest"]
    f = lambda x, y: (dx + (x - cx) / cw * dw, dy + (y - cy) / ch * dh)
    a, b = f(x0, y0); c, d = f(x1, y1)
    return (max(dx, a), max(dy, b), min(dx + dw, c), min(dy + dh, d))

def seg_crop(seg, q):
    """Crop window (x, y, w, h) in source px for zoom progress q (1 = full zoom)."""
    x, y, w, h = seg["crop"]; z = seg.get("zoom")
    if not z: return x, y, w, h
    S = 1 + (z["scale"] - 1) * (q if z["mode"] == "smooth" else (1 - q) if z["mode"] == "out" else 1.0)   # Renom: "out" pulls back to wide
    zw, zh = w / S, h / S; fx, fy = z["focus"]
    return x + (w - zw) * fx, y + (h - zh) * fy, zw, zh

# ============================================================================ build
def load_spec(path):
    spec = json.load(open(path)); spec["_base_dir"] = os.path.dirname(os.path.abspath(path)); spec["_path"] = os.path.abspath(path)
    if not spec.get("input"): raise SystemExit("spec needs 'input'")
    spec["input"] = spec["input"] if os.path.isabs(spec["input"]) else os.path.join(spec["_base_dir"], spec["input"])
    return spec

def get_faces(spec):
    if spec.get("face_detect") is False: return FaceTrack([])
    fp = spec.get("face_track") or os.path.splitext(spec["input"])[0] + ".faces.json"
    fp = fp if os.path.isabs(fp) else os.path.join(spec["_base_dir"], fp)
    if os.path.isfile(fp): return FaceTrack.load(fp)
    try:
        samples = detect_faces(spec["input"]); json.dump({"samples": samples}, open(fp, "w")); return FaceTrack.load(fp)
    except Exception as e:
        print(f"[mograph] face detection unavailable ({type(e).__name__}); layouts will not avoid faces", file=sys.stderr)
        return FaceTrack([])

def scene_list(spec):
    out = []
    for i, s in enumerate(spec.get("scenes", [])):
        s = dict(s); s.setdefault("scene_id", f"scene_{i + 1:03d}"); s.setdefault("layout", "talking_head")
        s["start"] = float(s["start"]); s["end"] = float(s["end"]); out.append(s)
    return out

def build_segments(ctx, scenes):
    info, tm = ctx.info, ctx.tm; sw, sh = info["width"], info["height"]; W, H = ctx.W, ctx.H
    ar = W / H
    bw, bh = (sh * ar, sh) if sw / sh > ar else (sw, sw / ar)
    zooms = [dict(z) for z in ctx.spec.get("zooms", [])]
    for s in scenes:
        if s.get("zoom"): z = s["zoom"] if isinstance(s["zoom"], dict) else {}; zooms.append({**z, "start": z.get("start", s["start"]), "end": z.get("end", s["end"])})
    pts = {0.0, tm.duration}
    for s in scenes:
        if s.get("layout") in ("split_screen", "talking_head") or s.get("zoom") or s.get("footage") or s.get("speaker_y") or bw < sw - 2 or bh < sh - 2 \
                or (ctx.canvas is not None and (s.get("card_y") is not None or "card" in s or s.get("canvas_mode"))):
            pts.add(round(tm.out(s["start"]), 4)); pts.add(round(tm.out(s["end"]), 4))
    for z in zooms: pts.add(round(tm.out(z["start"]), 4)); pts.add(round(tm.out(z["end"]), 4))
    pts = sorted(p for p in pts if 0 <= p <= tm.duration)
    segs = []
    for a, b in zip(pts, pts[1:]):
        if b - a < 1.0 / ctx.fps: continue
        m = (a + b) / 2; sa, sb = tm.src(a), tm.src(b - 1e-3)
        sc = next((s for s in scenes if s.get("layout") == "split_screen" and tm.out(s["start"]) <= m < tm.out(s["end"])), None)
        face = ctx.faces.median(sa, sb) if ctx.faces else None
        fcx = (face[0] + face[2] / 2) * sw if face else sw / 2
        fcy = (face[1] + face[3] / 2) * sh if face else sh * 0.42
        if sc:
            dest = ctx.split_area(sc, "speaker"); dar = dest[2] / dest[3]
            ch_ = min(sh, (face[3] * sh * 3.4) if face else sh); cw_ = ch_ * dar
            if cw_ > sw: cw_ = sw; ch_ = cw_ / dar
            cx = clamp(fcx - cw_ / 2, 0, sw - cw_); cy = clamp(fcy - ch_ * 0.40, 0, sh - ch_)
            seg = {"a": a, "b": b, "kind": "split", "crop": (cx, cy, cw_, ch_), "dest": dest, "scene": sc["scene_id"]}
        elif ctx.canvas is not None and (ctx.scene_at_out(m, "card") or {}).get("card", True) is not False:
            cs_ = ctx.scene_at_out(m, "card_y") or ctx.scene_at_out(m, "card_width") or {}
            dest = ctx.card_rect(cs_); dar = dest[2] / dest[3]
            cw_, ch_ = (sh * dar, sh) if sw / sh > dar else (sw, sw / dar)
            zc = float((ctx.scene_at_out(m, "card_zoom") or {}).get("card_zoom", ctx.canvas.get("zoom", 1.0)))
            cw_, ch_ = cw_ / zc, ch_ / zc
            cx = clamp(fcx - cw_ / 2, 0, sw - cw_); cy = clamp(fcy - ch_ * 0.45, 0, sh - ch_)
            seg = {"a": a, "b": b, "kind": "card", "crop": (cx, cy, cw_, ch_), "dest": dest}
        else:
            sy = next((s.get("speaker_y") for s in scenes if s.get("speaker_y") and tm.out(s["start"]) <= m < tm.out(s["end"])), None) \
                 or ctx.spec.get("speaker_y", 0.40)
            cx = clamp(fcx - bw / 2, 0, sw - bw); cy = clamp(fcy - bh * sy, 0, sh - bh) if bh < sh - 2 else 0
            seg = {"a": a, "b": b, "kind": "frame", "crop": (cx, cy, bw, bh), "dest": (0, 0, W, H)}
        ft = next((s for s in scenes if s.get("footage") and tm.out(s["start"]) <= m < tm.out(s["end"])), None)
        if ft: seg["footage"] = ft["footage"]
        z = next((z for z in zooms if tm.out(z["start"]) <= m < tm.out(z["end"])), None)
        if z and seg["kind"] in ("frame", "card"):
            S = float(z.get("scale", ctx.tk["zoom_scale"]))
            x, y, w, h = seg["crop"]
            if z.get("focus"): fx, fy = z["focus"]
            elif face:  # keep the face at ~40% height of the zoomed window
                zw, zh = w / S, h / S
                fx = clamp((fcx - zw / 2 - x) / max(1, w - zw)); fy = clamp((fcy - zh * 0.4 - y) / max(1, h - zh))
            else: fx, fy = 0.5, 0.42
            seg["zoom"] = {"scale": S, "mode": z.get("mode", "cut"), "focus": (fx, fy), "ramp": float(z.get("ramp", min(1.2, (b - a) * 0.6)))}
        segs.append(seg)
    merged = []
    for s in segs:
        if merged and merged[-1]["kind"] == s["kind"] == "frame" and not s.get("zoom") and not merged[-1].get("zoom") \
                and not s.get("footage") and not merged[-1].get("footage") \
                and all(abs(p - q) < 1 for p, q in zip(merged[-1]["crop"], s["crop"])):
            merged[-1]["b"] = s["b"]
        else: merged.append(s)
    if merged: merged[0]["a"] = 0.0; merged[-1]["b"] = tm.duration
    for s1, s2 in zip(merged, merged[1:]): s2["a"] = s1["b"]
    return merged

def build(spec, draft=False):
    info = probe(spec["input"])
    words = load_words(spec.get("words"), spec["_base_dir"])
    cuts = [list(c) for c in spec.get("cuts", [])]
    tp = spec.get("tighten_pauses")
    if tp and words:
        tp = tp if isinstance(tp, dict) else {}
        cuts += pause_cuts(words, tp.get("max_gap", 0.6), tp.get("keep", 0.3), lead=tp.get("lead", 0.0), tail=tp.get("tail", 0.6), duration=info["duration"])
    tm = TimeMap(info["duration"], cuts)
    faces = get_faces(spec)
    ctx = Ctx(spec, info, tm, faces, draft)
    scenes = scene_list(spec)
    inj = []   # spec "transitions": quick footage-level blur-through or one-frame invert flash at a cut
    for tr in spec.get("transitions", []):
        at = float(tr["at"]); typ = tr.get("type", "blur")
        if typ == "invert": inj.append({"start": at, "end": at + float(tr.get("dur", 1.5 / info["fps"])), "footage": {"invert": True}})
        elif typ == "blur":
            d = float(tr.get("dur", 0.24)); bl = float(tr.get("strength", 18))
            inj += [{"start": at, "end": at + d / 2, "footage": {"blur": bl}}, {"start": at + d / 2, "end": at + d, "footage": {"blur": bl * 0.4}}]
    for i, x in enumerate(inj):
        x.update({"scene_id": f"transition_{i + 1:02d}", "layout": "talking_head", "purpose": "transition", "_transition": True})
    scenes = inj + scenes; ctx.scenes = scenes
    out_words = []
    for w in words:
        mid = (w["start"] + w["end"]) / 2
        if tm.removed(mid): continue
        out_words.append({**w, "start": tm.out(w["start"]), "end": max(tm.out(w["end"]), tm.out(w["start"]) + 0.05)})
    ctx.words_src, ctx.words_out = words, out_words
    ctx.segments = build_segments(ctx, scenes)
    els = []
    # captions first: they own their band
    cap = spec.get("captions", True if out_words else False)
    if cap and out_words:
        cfg = dict(cap) if isinstance(cap, dict) else {}
        hide = []
        for s in scenes:
            beh = s.get("caption_behavior") or ("hide" if s.get("component") in ("end_card", "cta") else "show")
            if beh == "hide": hide.append((tm.out(s["start"]), tm.out(s["end"])))
        # vertical split-screen: captions move up to the seam over the speaker half, clear of the graphic
        moved = []
        if ctx.vertical:
            for s in scenes:
                if s.get("layout") == "split_screen" and s.get("caption_behavior", "show") != "hide":
                    moved.append((tm.out(s["start"]), tm.out(s["end"]))); s["_captions_moved"] = True
        cfg["_hide"] = hide + moved
        if ctx.canvas is not None and cfg.get("style", ctx.tk["caption_style"]) == "stack":
            # GS captions sit beside the speaker card: one caption track per card position / side
            groups = {}
            for sg in ctx.segments:
                sc_ = ctx.scene_at_out((sg["a"] + sg["b"]) / 2, "caption_side")
                side = (sc_ or {}).get("caption_side") or ctx.canvas.get("caption_side", "below")
                key = (tuple(sg["dest"]) if sg["kind"] == "card" else None, side)
                groups.setdefault(key, []).append((sg["a"], sg["b"]))
            size = cfg.get("size", ctx.tk["caption_size"] or 84) * ctx.u; Lh = size * 1.25; gap = 40 * ctx.u
            for gi, ((dest, side), rngs) in enumerate(groups.items()):
                c2 = dict(cfg); c2["_hide"] = hide; c2["_only"] = rngs
                if dest is None: c2.setdefault("position", 0.66)
                else: c2["position"] = ((dest[1] + dest[3] + gap + Lh / 2) if side == "below" else (dest[1] - gap - Lh / 2)) / ctx.H
                ce = Captions(ctx, out_words, c2); ce.idx = f"captions_{gi + 1}"; els.append(ce)
            ctx.caption_band = None   # the band moves with the card; place stacked graphics explicitly (position [x, y])
            moved = []
        else:
            ce = Captions(ctx, out_words, cfg); ce.idx = "captions"; els.append(ce)
            ctx.caption_band = (0, ce.y, ctx.W, ce.y + ce.h)
        if moved:
            sp = ctx.split_area(next(s for s in scenes if s.get("_captions_moved")), "speaker")
            c2 = dict(cfg); c2["_hide"] = hide; c2["_only"] = moved
            c2["position"] = (sp[1] + sp[3] - ce.h / 2 - 40 * ctx.u) / ctx.H
            ce2 = Captions(ctx, out_words, c2); ce2.idx = "captions_split"; els.append(ce2)
    if ctx.canvas is not None: els.append(mg_social.CanvasFrame(ctx))
    for s in scenes:
        comp = s.get("component")
        if s["layout"] == "talking_head" and not comp: continue
        if comp in ("lower_third",): el = LowerThird(ctx, s)
        elif comp == "callout": el = Callout(ctx, s)
        elif comp in COMPONENTS:
            if comp in ("end_card", "cta"): s["layout"] = "full_screen"
            if comp == "interruption":
                s["layout"] = "full_screen"; s.setdefault("transition", "cut"); s.setdefault("intro", 0.0); s.setdefault("outro", 0.0)
            if comp in ("collage", "mosaic") and (s.get("params", {}).get("mosaic") or comp == "mosaic"):
                s.setdefault("params", {})["mosaic"] = True; s["layout"] = "full_screen"
            if s.get("behind_subject"): s["layout"] = "overlay"; s.setdefault("position", "upper")
            if comp in ("editorial_word", "mixed_type") and s["layout"] == "overlay": s.setdefault("surface", "dark")   # ivory type over footage
            if s["layout"] == "talking_head": s["layout"] = "overlay"
            el = SceneElement(ctx, s, COMPONENTS[comp])
        else:
            raise SystemExit(f"{s['scene_id']}: unknown component '{comp}'. Known: lower_third, callout, {', '.join(COMPONENTS)}")
        el.idx = s["scene_id"]
        el.behind = bool(s.get("behind_subject"))
        if getattr(el, "layout", "overlay") == "overlay" and not el.behind:   # an explicit position never pushes a graphic off screen
            sL, sT, sR, sB = ctx.safe_box()
            if el.w <= sR - sL and not (sL <= el.x and el.x + el.w <= sR):
                el.x = clamp(el.x, sL, sR - el.w)
            elif el.w > sR - sL:   # wider than the safe area: centre it on the safe area, never off the frame
                el.x = clamp((sL + sR) / 2 - el.w / 2, 0, max(0, ctx.W - el.w))
            if el.h <= sB - sT and not (sT <= el.y and el.y + el.h <= sB):
                el.y = clamp(el.y, sT, sB - el.h)
        if el.kind in ("lower_third", "scene") and getattr(el, "layout", "overlay") == "overlay" and ctx.caption_band and not el.behind:
            if el.y + el.h > ctx.caption_band[1] and el.y < ctx.caption_band[3] and not s.get("allow_caption_overlap"):
                el.y = max(0, ctx.caption_band[1] - el.h - 20 * ctx.u)   # clear of the 18u caption pad
        if getattr(el, "layout", "overlay") == "overlay" or el.kind in ("lower_third", "callout"):
            ctx.occupied.append((el.start, el.start + el.dur, el.box()))
        els.append(el)
    g = spec.get("logo")
    if g and (ctx.tk.get("logo") or (isinstance(g, dict) and g.get("path"))):
        le = Logo(ctx, g if isinstance(g, dict) else {}); le.idx = "logo"
        le.hide = [(e.start, e.start + e.dur) for e in els if getattr(e, "layout", "") == "full_screen"]
        els.append(le)
    for i, d in enumerate(spec.get("disclosures", [])):
        de = Disclosure(ctx, d); de.idx = f"disclosure_{i + 1}"; els.append(de)
    if spec.get("progress_bar"):
        pe = ProgressBar(ctx, spec["progress_bar"] if isinstance(spec["progress_bar"], dict) else {}); pe.idx = "progress_bar"; els.append(pe)
    keep_captions_clear(ctx, els)
    for e in els:  # clamp to the output timeline
        if e.start + e.dur > ctx.duration + 0.01: e.dur = max(0.1, ctx.duration - e.start)
    return ctx, els

def keep_captions_clear(ctx, els):
    """Captions never sit on a graphic (Renom). Overlay graphics are placed around the captions where
    they can be, but a graphic given an explicit position, a disclosure or logo, or any graphic on a
    grid_stack board (whose captions follow the speaker card) can land on them. For every stretch where
    something would cover a caption track, the captions move to the nearest clear spot for that stretch.
    Moves are calm: a stretch is widened to whole phrases (a caption never jumps mid-sentence), stretches
    close together are merged, and a moved caption holds its spot at least MOVE_HOLD seconds. The new
    spot avoids every graphic, the speaker card and the face. Only when no spot exists do the captions
    hide, and that is reported as a warning."""
    MOVE_HOLD, MERGE_GAP = 2.0, 2.5
    pad = 18 * ctx.u; L, T, R, B = ctx.safe_box(); canvas = ctx.canvas is not None
    def is_gfx(e):
        if e.kind in ("lower_third", "callout", "disclosure", "logo"): return True
        if e.kind != "scene" or getattr(e, "behind", False): return False
        if e.layout == "overlay": return True
        return canvas and e.layout in ("full_screen", "split_screen")   # on a board the captions would sit on the card
    gfx = [e for e in els if is_gfx(e)]
    for cap in [e for e in els if e.kind == "captions"]:
        tw_ = cap.maxw / SS; x0 = (ctx.W - tw_) / 2
        def cap_box(y, h=cap.h): return (x0, y, x0 + tw_, y + h)
        def shown(a, b):   # parts of [a, b) where this track would show
            parts = [(a, b)] if not cap.only else [(max(a, p), min(b, q)) for p, q in cap.only if min(b, q) > max(a, p)]
            return [(p, q) for p, q in parts if not any(h0 <= p and q <= h1 for h0, h1 in cap.hide)]
        def snap(t, end):
            """Widen a time to the bounds of the phrase showing then."""
            for p in cap.phrases:
                s0, s1 = p[0]["start"] - 0.05, p[0]["_end"]
                if s0 <= t < s1 or (end and s0 < t <= s1): return s1 if end else s0
            return t
        lo, hi = cap.start, cap.start + cap.dur
        hits = []
        for g in gfx:
            if inter(cap_box(cap.y), expand(g.box(), pad)) <= 0: continue
            hits += shown(max(lo, g.start - 0.15), min(hi, g.start + g.dur + 0.15))
        wins = []
        for a, b in sorted((snap(a, False), snap(b, True)) for a, b in hits):
            if b - a < MOVE_HOLD: b = snap(min(hi, a + MOVE_HOLD), True)
            if wins and a <= wins[-1][1] + MERGE_GAP: wins[-1][1] = max(wins[-1][1], b)
            else: wins.append([a, b])
        for k, (a, b) in enumerate(wins):
            obst = [expand(g.box(), pad) for g in gfx if min(b, g.start + g.dur) > max(a, g.start)]
            for sg in ctx.segments:   # the speaker card / split half: captions never cover the speaker's window
                if sg["kind"] in ("card", "split") and min(b, sg["b"]) > max(a, sg["a"]):
                    dx, dy, dw, dh = sg["dest"]; obst.append(expand((dx, dy, dx + dw, dy + dh), 12 * ctx.u))
            face = ctx.face_box_out(a, b)
            if face: obst.append(expand(face, 0.04 * ctx.W))
            cands = []
            if canvas:
                sg = ctx.seg_at((a + b) / 2)
                if sg and sg["kind"] == "card": cands.append(sg["dest"][1] - 40 * ctx.u - cap.h)    # above the speaker card
            for ob in obst: cands += [ob[3], ob[1] - cap.h]                                          # just below / above
            step = 0.02 * ctx.H; y = T
            while y + cap.h <= B: cands.append(y); y += step
            cands.sort(key=lambda y: abs(y - cap.y))                                                 # nearest first
            new_y = next((y for y in cands if T <= y and y + cap.h <= B and abs(y - cap.y) > 1
                          and not any(inter(cap_box(y), ob) > 0 for ob in obst)), None)
            cap.hide.append((a, b))
            if new_y is None:
                ctx.issue("warn", f"captions hidden {a:.1f}-{b:.1f}s: a graphic covers their place and there is no clear spot"); continue
            c2 = dict(cap.cfg); c2["position"] = (new_y + cap.h / 2) / ctx.H
            c2["_only"] = [(a, b)]; c2["_hide"] = [h for h in cap.hide if h != (a, b)]
            if cap.style == "stack": c2["_force_stack"] = True
            moved = Captions(ctx, ctx.words_out, c2); moved.idx = f"{cap.idx}_moved{k + 1}"
            moved.only = [(a, b)] if not cap.only else [(max(a, p), min(b, q)) for p, q in cap.only if min(b, q) > max(a, p)]
            els.append(moved)

def z_order(e):
    if e.kind == "canvas": return -3
    if getattr(e, "behind", False): return -2
    if e.kind == "matte": return -1
    if e.kind == "captions": return 2
    if e.kind in ("logo", "disclosure"): return 3
    if e.kind == "progress_bar": return 4
    if getattr(e, "layout", "") == "full_screen": return 1
    return 0

# ============================================================================ legibility (Renom)
# Text must never blend into what's behind it. Before rendering, every graphic that draws text straight
# onto the picture (captions, panel-less overlays such as stat captions, disclosures) is drawn on the
# actual frames behind it, and the contrast between each letter and the pixels under it is measured.
# If too many letters fall under 3:1 (WCAG large-text minimum), the text is recoloured for the
# background (dark ink on light, light on dark, accents darkened/lightened with their hue kept); if the
# background is mixed or busy and it still doesn't read, the text gets a soft contrasting halo.
LEGIBLE = 3.0      # contrast every letter should reach
LEGIBLE_PCT = 8    # ... measured at this percentile of letter pixels (a few stray pixels don't count, a word does)
LUM_MID = 0.179    # luminance where white and black text have equal contrast: above it a background is "light"

def _needs_legibility(e):
    if e.kind == "captions": return e.style != "strip"            # strip draws its own bar
    if e.kind == "disclosure": return True
    # panel-less overlays: letters straight on the picture, or cards (chat bubbles) that need an edge
    # to stand off a board of the same colour; the soft backing gives them one
    if e.kind == "scene": return e.layout == "overlay" and not e.comp.wants_panel
    return False

def _toks_for(T, tone, bg_l):
    """Tokens for text on a light (tone 'light') or dark background of luminance bg_l (its worst part)."""
    def neutral(c): r, g, b = rgba(c)[:3]; return max(r, g, b) - min(r, g, b) < 40
    if tone == "light":
        L = surface_tokens(T, "light") if all(k in T for k in ("card", "ink", "ink_muted")) else dict(T, _surface="light")
        for k in ("text", "ink", "ink_accent", "accent"):
            if k in L: L[k] = fit_contrast(L[k], bg_l, 4.5, lighter=False)
        for k in ("muted", "ink_muted"):
            if k in L: L[k] = fit_contrast(L[k], bg_l, 3.5, lighter=False)
    else:
        L = dict(T); L.pop("_surface", None)
        if rel_lum(L.get("text", "#FFFFFF")) < 0.4: L["text"] = "#FFFFFF"
        if neutral(L.get("accent", "#FFFFFF")): L["accent"] = L["text"]   # a grey/black accent has no hue to keep
        for k in ("text", "accent"): L[k] = fit_contrast(L[k], bg_l, 7.0, lighter=True)
        L["muted"] = fit_contrast(L.get("muted", L["text"]), bg_l, 3.5, lighter=True)
    return L

def legibility_pass(ctx, els, spec, log=print):
    if os.environ.get("MOGRAPH_LEGIBILITY", "1") == "0": return
    import numpy as np
    order = sorted(els, key=lambda e: (z_order(e), e.start))
    iw, ih = ctx.info["width"], ctx.info["height"]; base_cache = {}; frame_cache = {}

    # what to sample: (element, [(times, apply_tokens, apply_halo, label)])
    plans = []
    for el in order:
        if not _needs_legibility(el): continue
        T0 = el.T if el.kind != "scene" else el.ST; jobs = []
        if el.kind == "captions":
            # the background changes under captions, so decide per run of phrases (~2.5 s or more)
            runs, cur = [], []
            for ph in el.phrases:
                cur.append(ph)
                if ph[0]["_end"] - cur[0][0]["start"] >= 2.5: runs.append(cur); cur = []
            if cur: runs.append(cur)
            for run in runs:
                pick = [run[0], run[-1]] if len(run) > 1 else run
                times = [min(p[0]["_end"] - 0.02, max(w["end"] for w in p)) for p in pick]
                def toks(tone, bl, run=run, T0=T0):
                    for p in run:
                        p[0]["_T"] = _toks_for(T0, tone, bl)
                        if tone == "light": p[0]["_stroke"] = 0
                def halo(h, run=run):
                    for p in run: p[0]["_halo"] = h
                jobs.append((times, toks, halo, f"{el.idx} {run[0][0]['start']:.1f}-{run[-1][0]['_end']:.1f}s"))
        else:
            a = el.start + min(max(0.6, el.intro + 0.2), el.dur * 0.5); b = el.start + max(el.dur - el.outro - 0.05, el.dur * 0.5)
            def toks(tone, bl, el=el, T0=T0):
                el.retone(_toks_for(T0, tone, bl))
                if el.kind == "disclosure" and tone == "light": el.shadow_px = 0
            def halo(h, el=el):
                if el.kind == "scene": el.make_room(int(30 * ctx.u)); under.clear()
                el.halo = h
            jobs.append(([a, (a + b) / 2, b], toks, halo, el.idx))
        plans.append((el, jobs))
    if not plans: return

    def base(t):
        k = round(t, 2)
        if k not in base_cache: base_cache[k] = base_frame_pil(ctx, src_frame(spec["input"], ctx.tm.src(t), iw, ih), t)
        return base_cache[k]
    # fetch every camera frame the pass needs up front, several at a time
    with ThreadPoolExecutor(max_workers=4) as ex:
        list(ex.map(base, sorted({round(t, 2) for _, jobs in plans for j in jobs for t in j[0]})))

    def lum(a):
        a = a.astype(np.float32) / 255.0
        a = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
        return a[..., 0] * 0.2126 + a[..., 1] * 0.7152 + a[..., 2] * 0.0722
    def frame_of(e, t):
        k = e.frame_key(t - e.start)
        if k is None: return e.frame(t - e.start)
        k = (e.idx, repr(k), id(e.halo))
        if k not in frame_cache: frame_cache[k] = e.frame(t - e.start)
        return frame_cache[k]
    under = {}
    def behind(el, t):
        """The picture behind el at output time t: camera frame plus every graphic drawn before el."""
        k = (el.idx, round(t, 2))
        if k not in under:
            img = base(t).copy()
            for e in order:
                if e is el: break
                if e.start <= t < e.start + e.dur and not getattr(e, "behind", False):
                    img.alpha_composite(frame_of(e, t), (int(round(e.x)), int(round(e.y))))
            x, y = int(round(el.x)), int(round(el.y))
            under[k] = lum(np.asarray(img.crop((x, y, x + int(el.w), y + int(el.h))).convert("RGB")))
        return under[k]
    def measure(el, times):
        """Contrast of el's letters against the pixels under them. Each line of text is scored on its own
        (a small line over footage must read as well as a big one over a light board); the worst line counts."""
        lt, lb, lines = [], [], []
        for t in times:
            fg = np.asarray(el.frame(t - el.start))
            m = fg[..., 3] > 200
            if m.sum() < 40: continue
            bg = behind(el, t)
            if bg.shape != m.shape: continue
            ft = lum(fg[..., :3])
            if el.kind == "captions" and el.stroke >= 2 and (ft[m] > 0.5).mean() > 0.2:
                m = m & (ft > 0.05)   # light letters with a dark outline: score the letters, not the outline
            rows = np.flatnonzero(m.any(axis=1))
            for r in np.split(rows, np.flatnonzero(np.diff(rows) > 2) + 1):   # text lines = runs of rows with ink
                mm = np.zeros_like(m); mm[r[0]:r[-1] + 1] = m[r[0]:r[-1] + 1]
                if mm.sum() < 40: continue
                a, b = ft[mm], bg[mm]
                ratio = (np.maximum(a, b) + 0.05) / (np.minimum(a, b) + 0.05)
                lines.append((float(np.percentile(ratio, LEGIBLE_PCT)), float((b > LUM_MID).mean())))
                lt.append(a); lb.append(b)
        if not lines: return None
        lt, lb = np.concatenate(lt), np.concatenate(lb); lights = [l for _, l in lines]
        return {"score": min(sc for sc, _ in lines), "light": float((lb > LUM_MID).mean()),
                "mixed": min(lights) < 0.25 and max(lights) > 0.75,
                "text_l": float(np.median(lt)), "text_hi": float(np.percentile(lt, 90)), # reference luminance for each side: the brightest of the dark pixels, the darkest of the light ones
                "dark_ref": float(np.percentile(lb[lb <= LUM_MID], 85)) if (lb <= LUM_MID).any() else LUM_MID,
                "light_ref": float(np.percentile(lb[lb > LUM_MID], 15)) if (lb > LUM_MID).any() else LUM_MID}

    for el, jobs in plans:
        # outlined captions (and box captions, whose outline + box are their own backing) read on footage
        # and mixed backgrounds as they are; they only change on a plainly light background, to dark ink
        for times, apply_toks, apply_halo, label in jobs:
            r0 = measure(el, times)
            if r0 is None: continue
            # a dark outline only helps light letters; dark letters with a dark outline are judged like any text
            if el.kind == "captions" and el.stroke >= 2 and r0["text_hi"] > 0.5:
                if r0["light"] >= 0.9 and r0["text_hi"] > 0.5:   # light fill (the outline is dark) on a light board
                    apply_toks("light", r0["light_ref"]); log(f"[mograph] legibility: {label} switched to dark text on a light background")
                continue
            if r0["score"] >= LEGIBLE: continue
            mixed = r0["mixed"] or 0.25 < r0["light"] < 0.75
            tone = "light" if r0["light"] >= 0.5 else "dark"
            apply_toks(tone, r0["light_ref"] if tone == "light" else r0["dark_ref"])
            r1 = measure(el, times) or r0
            what = f"recoloured for a {tone} background"
            if r1["score"] < LEGIBLE or (mixed and r1["score"] < 4.5):
                apply_halo(("#FFFFFF", 0.85) if r1["text_l"] < LUM_MID else ("#000000", 0.7)); what += " + soft backing"
            log(f"[mograph] legibility: {label} {what} (worst line {r0['score']:.1f}:1 -> {r1['score']:.1f}:1 before any backing)")

# ============================================================================ accuracy / compliance
WORDNUM = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
                                      "sixteen seventeen eighteen nineteen".split())}
WORDNUM.update({w: 10 * (i + 2) for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())})
SCALE = {"hundred": 1e2, "thousand": 1e3, "k": 1e3, "million": 1e6, "m": 1e6, "mm": 1e6, "billion": 1e9, "b": 1e9, "bn": 1e9, "trillion": 1e12}
PRODUCT_RE = re.compile(r"\b\d{1,2}:\d{2}(?::\d{2})?\b|\b(401|403|457)\s*\(\s*[kKbB]\s*\)|\b(529|1031|1040|1099|1035)\b|\bW-?2\b|\b(Form|Section|Rule|Reg\.?|Regulation)\s+\w+", re.I)
NUM_RE = re.compile(r"([$€£])?\s?(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?\s*(%|percent|k|K|M|MM|B|bn|million|billion|thousand|trillion)?(?![\w])")

def figures_in(s):
    s = PRODUCT_RE.sub(" ", str(s)); out = []
    for m in NUM_RE.finditer(s):
        v = float(m.group(2).replace(",", "") + (m.group(3) or "")); suf = (m.group(4) or "").lower()
        if suf in SCALE: v *= SCALE[suf]
        out.append((m.group(0).strip(), v))
    return out

def spoken_values(words):
    toks = [re.sub(r"[^\w$%.,]", "", w["word"].lower()).strip(".,") for w in words]
    vals = set(); i = 0
    while i < len(toks):
        t = toks[i]
        m = re.match(r"^\$?(\d[\d,]*)(\.\d+)?(%|k|m|b|bn)?$", t)
        if m:
            v = float(m.group(1).replace(",", "") + (m.group(2) or "")); suf = m.group(3)
            if suf in SCALE: v *= SCALE[suf]
            nxt = toks[i + 1] if i + 1 < len(toks) else ""
            if nxt in SCALE and not suf: v *= SCALE[nxt]; i += 1
            vals.add(v); i += 1; continue
        if t in WORDNUM or (t == "a" and i + 1 < len(toks) and toks[i + 1] in SCALE):
            total, cur, j, dec = 0.0, 0.0, i, None
            while j < len(toks):
                w = toks[j]
                if w in WORDNUM:
                    if dec is not None: dec += str(WORDNUM[w]); j += 1; continue
                    cur += WORDNUM[w]
                elif w == "a" and j == i: cur = 1
                elif w == "point" and dec is None: dec = "."
                elif w in ("hundred",): cur = (cur or 1) * 100
                elif w in SCALE and w not in ("k", "m", "b", "mm", "bn"):
                    if dec: cur = float(f"{int(cur)}{dec}") if dec != "." else cur; dec = None
                    total += (cur or 1) * SCALE[w]; cur = 0
                elif w == "and": pass
                else: break
                j += 1
            if dec and dec != ".": cur = float(f"{int(cur)}{dec}")
            vals.add(total + cur); i = max(j, i + 1); continue
        i += 1
    return vals

def approved(spec):
    out = []
    for a in spec.get("approved_figures", []):
        if isinstance(a, dict): out += [(v, bool(a.get("hypothetical"))) for _, v in figures_in(a.get("figure", ""))]
        else: out += [(v, False) for _, v in figures_in(a)]
    return out

def strings_and_numbers(p, skip=("cues", "path", "tone", "kind", "id", "from", "to", "highlight", "orientation", "marker", "align", "reveal",
                                  "position", "number", "handle", "avatar", "images", "role", "variant", "format", "bad", "at",
                                  "type_start", "send_at", "follow_at", "strike_at", "start_in", "size", "height", "width", "crop", "labels")):
    out = []
    def walk(k, v):
        if k in skip: return
        if isinstance(v, str): out.append(("text", v))
        elif isinstance(v, bool): return
        elif isinstance(v, (int, float)) and k in ("amount", "value", "y", "values"): out.append(("num", v))
        elif isinstance(v, dict): [walk(kk, vv) for kk, vv in v.items()]
        elif isinstance(v, list): [walk(k, vv) for vv in v]
    walk("", p); return out

def check_accuracy(ctx, scenes):
    spoken = spoken_values(ctx.words_src); appr = approved(ctx.spec)
    def ok(v):
        if any(abs(v - s) <= max(0.5, abs(s) * 0.005) for s in spoken): return "spoken"
        for a, hyp in appr:
            if abs(v - a) <= max(0.005, abs(a) * 0.005): return "hypothetical" if hyp else "approved"
        return None
    for s in scenes:
        p = s.get("params", {}); sid = s["scene_id"]; hyp = bool(s.get("hypothetical")); notes = []
        if s.get("component") in (None, "lower_third", "end_card", "cta") and not p: continue
        for kind, v in strings_and_numbers(p):
            figs = figures_in(v) if kind == "text" else [(str(v), float(v))]
            for txt, val in figs:
                if val == 0: continue   # a zero baseline is not a claim
                if s.get("component") == "line_chart" and kind == "text" and txt.isdigit() and 1900 <= val <= 2100: continue
                src = ok(val)
                if src is None and s.get("data_source"): src = "data_source"
                if src is None:
                    ctx.issue("error", f"figure '{txt}' is not in the transcript, approved_figures or a scene data_source; remove it or get it approved", sid)
                elif src == "hypothetical": hyp = True
                notes.append(f"{txt}: {src}")
        if hyp and not p.get("disclosure"):
            ctx.issue("error", "hypothetical figures shown without a 'disclosure' in params", sid)
        c = s.get("component")
        if c == "number_decomposition":
            tot = p.get("total", {}).get("amount"); parts = [x.get("amount") for x in p.get("parts", [])]
            if isinstance(tot, (int, float)) and parts and all(isinstance(x, (int, float)) for x in parts):
                if sum(parts) > tot + 1e-6: ctx.issue("error", "parts add up to more than the total", sid)
                if any(x < 0 for x in parts): ctx.issue("error", "negative part amounts are not supported", sid)
            elif any(isinstance(x, (int, float)) for x in parts) and not isinstance(tot, (int, float)):
                ctx.issue("error", "part amounts given without a numeric total amount", sid)
        if c == "bar_chart":
            for d in p.get("data", []):
                if not d.get("label"): ctx.issue("error", "every bar needs a label (do not rely on colour alone)", sid)
                if d.get("value", 0) < 0: ctx.issue("error", "negative bar values are not supported", sid)
        if c == "line_chart" and p.get("y_min", 0) != 0:
            ctx.issue("warn", "line chart y-axis does not start at zero; make sure the axis labels make that obvious", sid)
        s["_accuracy_auto"] = notes

# ============================================================================ checks
def check_captions(ctx, els):
    """Caption QA gate (Renom): every spoken word gets a caption, captions never sit on a graphic, the
    face or the platform UI, and phrases are readable (not flashed, not too fast)."""
    caps = [e for e in els if e.kind == "captions"]
    if not ctx.words_out: return
    if not caps:
        if ctx.spec.get("captions", True) is not False: ctx.issue("warn", "the video has speech but no captions", "captions")
        return
    L, T, R, B = ctx.safe_box()
    def visible(t):
        for c in caps:
            ph = c.phrase_at(t)
            if ph: return c, ph
        return None, None
    def ph_box(c, ph):
        k = ph[0].get("_k", 1.0); lines = {}
        for w in ph: lines.setdefault(w["_l"], []).append(w)
        wmax = max((ws[-1]["_x"] + ws[-1]["_w"] - ws[0]["_x"]) for ws in lines.values()) / SS
        hh = c.L / SS * ph[0]["_nl"] * (k if k < 1 else 1); cy = c.y + c.h / 2
        return (ctx.W / 2 - wmax / 2, cy - hh / 2, ctx.W / 2 + wmax / 2, cy + hh / 2)
    missed = [w for w in ctx.words_out if visible((w["start"] + w["end"]) / 2)[0] is None]
    if len(missed) > 0.05 * len(ctx.words_out):
        spans = []
        for w in missed:
            if spans and w["start"] - spans[-1][1] < 1.0: spans[-1][1] = w["end"]
            else: spans.append([w["start"], w["end"]])
        ctx.issue("warn", f"{len(missed)} of {len(ctx.words_out)} spoken words have no caption ("
                  + ", ".join(f"{a:.1f}-{b:.1f}s" for a, b in spans[:4]) + ")", "captions")
    gfx = [e for e in els if e.kind in ("lower_third", "callout", "disclosure") or
           (e.kind == "scene" and getattr(e, "layout", "") == "overlay" and not getattr(e, "behind", False))]
    hits, unsafe, flash, fast = {}, set(), 0, 0
    for c in caps:
        for ph in c.phrases:
            t = (ph[0]["start"] + ph[0]["_end"]) / 2
            if c.phrase_at(t) is not ph: continue
            bx = ph_box(c, ph)
            for g in gfx:
                if g.start <= t < g.start + g.dur and inter(bx, g.box()) > 0: hits.setdefault(g.idx, []).append(t)
            if bx[1] < T - 2 or bx[3] > B + 2 or bx[0] < L - 2 or bx[2] > R + 2: unsafe.add(round(t, 1))
            shown = ph[0]["_end"] - ph[0]["start"]
            if shown < (0.3 if c.style == "stack" else 0.5): flash += 1   # board captions are 1-3 word beats by design
            chars = sum(len(w["text"]) for w in ph) + len(ph) - 1
            if chars / max(0.3, shown) > 25: fast += 1
    for gid, ts in hits.items():
        ctx.issue("warn", f"captions sit on this graphic at {', '.join(f'{t:.1f}s' for t in ts[:3])}", gid)
    if unsafe:
        ctx.issue("warn", f"captions leave the safe zone (platform buttons / edges) at {', '.join(f'{t}s' for t in sorted(unsafe)[:4])}", "captions")
    n = sum(len(c.phrases) for c in caps[:1])
    if flash: ctx.issue("info", f"{flash} of {n} caption phrases flash by (under 0.5s, 0.3s on boards)", "captions")
    if fast: ctx.issue("info", f"{fast} of {n} caption phrases read faster than 25 characters/s", "captions")

def run_checks(ctx, els):
    scenes = ctx.scenes
    check_accuracy(ctx, scenes)
    check_captions(ctx, els)
    L, T, R, B = ctx.safe_box()
    for e in els:
        sid = e.idx
        if e.kind == "scene" and not getattr(e.comp, "skip_reading_check", False):
            # progressive reveals are read as they arrive: need enough total time, and a real hold after the last reveal
            c = e.comp; nw = c.words_on_screen(); n = max(1, len(c.cue_list or [0]))
            need_total = nw / 3.3 + 1.0; need_tail = 1.0 + (nw / n) / 3.3
            tail = e.dur - (c.last_cue() if c.cue_list else 0) - e.outro
            if e.dur - e.outro < need_total - 0.05 or tail < need_tail - 0.05:
                ctx.issue("warn", f"{nw} words on screen {e.dur:.1f}s with {tail:.1f}s hold after the last reveal "
                                  f"(want >= {need_total:.1f}s total and >= {need_tail:.1f}s hold); extend, reveal earlier or cut words", sid)
            if e.layout == "full_screen" and (e.ch > (B - T) * SS + 2 or e.cw > ctx.W * SS):
                ctx.issue("error", "content does not fit the frame; simplify or set a smaller 'scale'", sid)
        if e.kind in ("scene", "lower_third", "callout") and getattr(e, "layout", "overlay") == "overlay":
            bx = e.box(); face = ctx.face_box_out(e.start, e.start + e.dur)
            if getattr(e, "behind", False): face = None   # the speaker is matted on top of it
            if face and inter(bx, face) / max(1, area(face)) > 0.12:
                ctx.issue("warn", f"graphic covers {100 * inter(bx, face) / area(face):.0f}% of the speaker's face", sid)
            if bx[0] < L - 2 or bx[2] > R + 2 or bx[1] < T - 2 or bx[3] > B + 2:
                ctx.issue("warn", f"box {tuple(int(v) for v in bx)} leaves the safe zone", sid)
    ov = [e for e in els if e.kind in ("scene", "lower_third", "callout") and getattr(e, "layout", "overlay") == "overlay"]
    for i, a in enumerate(ov):
        for b in ov[i + 1:]:
            if min(a.start + a.dur, b.start + b.dur) - max(a.start, b.start) > 0.05 and inter(a.box(), b.box()) > 0:
                ctx.issue("warn", f"{a.idx} and {b.idx} overlap on screen", a.idx)
    for e in els:
        if e.kind == "scene" and e.layout in ("full_screen", "split_screen") and e.comp.cue_list:
            first = e.comp.first_reveal()
            if first > max(0.7, e.tt + 0.4):
                ctx.issue("warn", f"{e.layout} background is up {first:.1f}s before its first reveal (empty screen); "
                                  f"start the scene closer to the first cue", e.idx)
    gr = sorted([s for s in scenes if s.get("component") and s["layout"] in ("full_screen", "split_screen")], key=lambda s: s["start"])
    for a, b in zip(gr, gr[1:]):
        if b["start"] < a["end"] - 0.05: ctx.issue("error", f"{a['scene_id']} and {b['scene_id']} are both full/split screen at the same time", b["scene_id"])
    for s in scenes:
        if s["end"] <= s["start"]: ctx.issue("error", "scene ends before it starts", s["scene_id"])
        if s["start"] > ctx.info["duration"]: ctx.issue("error", "scene starts after the video ends", s["scene_id"])
    if ctx.words_src and not ctx.spec.get("words_verified"):
        ctx.issue("info", "transcript timings are provisional; spot-check a few graphic starts against the audio (stills/draft)")
    return ctx.issues

def print_issues(issues):
    for i in issues:
        print(f"  [{i['severity'].upper():5}] {i['scene'] or '-'}: {i['message']}")
    n = sum(1 for i in issues if i["severity"] == "error")
    print(f"[mograph] {n} error(s), {sum(1 for i in issues if i['severity'] == 'warn')} warning(s)")
    return n

# ============================================================================ rendering
def ffmpeg_fc_flag():
    v = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True).stdout
    m = re.search(r"version n?(\d+)", v)
    return "-/filter_complex" if m and int(m.group(1)) >= 7 else "-filter_complex_script"

def render_clip(el, path, fps):
    n = max(1, int(math.ceil(el.dur * fps)))
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{int(el.w)}x{int(el.h)}",
                          "-r", str(fps), "-i", "-", "-c:v", "qtrle", "-pix_fmt", "argb", path], stdin=subprocess.PIPE)
    prev_key, prev = object(), None
    for i in range(n):
        t = i / fps; key = el.frame_key(t)
        if key is not None and key == prev_key and prev is not None: p.stdin.write(prev); continue
        im = el.frame(t)
        if im.size != (int(el.w), int(el.h)): im = im.crop((0, 0, int(el.w), int(el.h)))
        prev = im.tobytes(); prev_key = key; p.stdin.write(prev)
    p.stdin.close(); p.wait()
    if p.returncode: raise SystemExit(f"clip encode failed: {el.idx}")
    return path

class Matte:
    """Speaker cut-out clip laid over a behind_subject graphic (style guide sec. 8 layer order)."""
    kind = "matte"
    def __init__(self, el, ctx):
        self.idx = f"{el.idx}_matte"; self.start, self.dur = el.start, el.dur; self.x = self.y = 0; self.w, self.h = ctx.W, ctx.H
        self.behind = False

def segmenter_for(ctx):
    try: return Segmenter(landscape=not ctx.vertical)
    except Exception as e:
        ctx.issue("warn", f"subject masking unavailable ({type(e).__name__}): pip install ai-edge-litert; behind_subject graphics drawn in front")
        return None

def render_matte(ctx, src, m, path, seg):
    info = probe(src); w, h = info["width"], info["height"]; n = max(1, int(math.ceil(m.dur * ctx.fps)))
    dec = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-ss", f"{m.start:.3f}", "-i", src, "-vf", f"fps={ctx.fps}", "-frames:v", str(n),
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    enc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{ctx.W}x{ctx.H}", "-r", str(ctx.fps),
                            "-i", "-", "-c:v", "qtrle", "-pix_fmt", "argb", path], stdin=subprocess.PIPE)
    seg.reset(); last = None
    for i in range(n):
        raw = dec.stdout.read(w * h * 3)
        if len(raw) == w * h * 3: last = Image.frombytes("RGB", (w, h), raw).convert("RGBA")
        if last is None: last = Image.new("RGBA", (w, h), (0, 0, 0, 255))
        base = base_frame_pil(ctx, last, m.start + i / ctx.fps); base.putalpha(seg.mask(base))
        enc.stdin.write(base.tobytes())
    dec.stdout.close(); dec.wait(); enc.stdin.close(); enc.wait()
    return path

def inset_info(e):
    c = e.comp; return (e.x + (e.ax + c.b) / SS, e.y + (e.ay + c.b) / SS, c.vw, c.vh)

_JOBS = []
def _job(i):
    e, path, fps = _JOBS[i]; return render_clip(e, path, fps)

def render_all(els, tmp, fps):
    """Render every graphic clip; biggest first, in forked worker processes where available (threads otherwise)."""
    global _JOBS
    order = sorted(range(len(els)), key=lambda i: -(els[i].w * els[i].h * els[i].dur))
    _JOBS = [(els[i], os.path.join(tmp, f"el_{i:03d}.mov"), fps) for i in order]
    n = max(1, os.cpu_count() or 2)
    try:
        import multiprocessing as mp
        with mp.get_context("fork").Pool(n) as pool: paths = pool.map(_job, range(len(_JOBS)), chunksize=1)
    except (ValueError, OSError, AttributeError):
        with ThreadPoolExecutor(max_workers=n) as ex: paths = list(ex.map(_job, range(len(_JOBS))))
    return {els[i].idx: paths[k] for k, i in enumerate(order)}

def apply_cuts(spec, ctx, tmp):
    tm = ctx.tm
    if not tm.cuts: return spec["input"]
    out = os.path.join(tmp, "cut.mp4"); k = len(tm.keep); has_a = ctx.info["has_audio"]; lines = []
    # Each kept range has its own seeked input (Renom): trimming one shared stream several ways made
    # ffmpeg hold every frame of the later ranges in memory until it reached them (over 1 GB for 90 s).
    seg_inputs = []
    for i, (a, b) in enumerate(tm.keep):
        args, back, cut = segment_input(spec["input"], a, b); seg_inputs += args
        lines.append(f"[{i + 1}:v]{back},{cut}[v{i}]")
        if has_a:
            d = b - a; f = min(0.012, d / 4)
            lines.append(f"[0:a]atrim=start={a:.4f}:end={b:.4f},asetpts=PTS-STARTPTS,afade=t=in:d={f:.3f},afade=t=out:st={d - f:.4f}:d={f:.3f}[a{i}]")
    lines.append("".join(f"[v{i}]" + (f"[a{i}]" if has_a else "") for i in range(k)) + f"concat=n={k}:v=1:a={1 if has_a else 0}[v]" + ("[a]" if has_a else ""))
    fc = os.path.join(tmp, "cuts.txt"); open(fc, "w").write(";\n".join(lines))
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", spec["input"], *seg_inputs, ffmpeg_fc_flag(), fc, "-map", "[v]"] + (["-map", "[a]"] if has_a else []) + \
          ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "10", "-threads", ENC_THREADS, "-c:a", "pcm_s16le", out.replace(".mp4", ".mov")]
    if subprocess.run(cmd).returncode: raise SystemExit("cut pass failed")
    return out.replace(".mp4", ".mov")

# Encoder threads (Renom): ffmpeg sizes thread pools from the CPUs it can see, which on a shared
# host can be dozens, and each H.264 encoder thread holds its own frames at 1080x1920.
ENC_THREADS = str(max(1, int(os.environ.get("MOGRAPH_THREADS", "8"))))
SEEK_LEAD = 0.5  # seconds decoded before a range starts, so its first frames match a straight read

def segment_input(path, a, b):
    """One range of a file as its own input (Renom): seeked to just before it, read a little past its
    end and decoded on two threads, so many ranges side by side stay small in memory. Returns the
    input args and the filter that puts its frames back on the file's own timeline and trims them to
    exactly [a, b), the same frames a trim of the whole stream keeps (so sound and picture stay in sync)."""
    s0 = max(0.0, a - SEEK_LEAD)
    args = ["-threads", "2", "-ss", f"{s0:.6f}", "-t", f"{b - s0 + 0.25:.6f}", "-i", path]
    return args, f"setpts=PTS+{s0:.6f}/TB", f"trim=start={a:.6f}:end={b:.6f},setpts=PTS-STARTPTS"

def base_filters(ctx, src=None, first=1):
    """The camera segments. Each one reads its own seeked input `first + i` (see segment_input) instead
    of one stream split N ways, which held the later segments' frames in memory (3.4 GB for 90 s)."""
    segs = ctx.segments; W, H, fps = ctx.W, ctx.H, ctx.fps; bg = ctx.tk["bg"].lstrip("#")[:6]
    lines = []; inputs = []
    for i, s in enumerate(segs):
        dx, dy, dw, dh = [int(v) for v in s["dest"]]; dw, dh = dw // 2 * 2, dh // 2 * 2
        z = s.get("zoom")
        args, back, cut = segment_input(src, s["a"], s["b"]); inputs += args
        ch = f"[{first + i}:v]{back},fps={fps},setsar=1,{cut}"
        if z and z["mode"] in ("smooth", "out"):
            x, y, w, h = s["crop"]
            ch += f",crop={int(w)}:{int(h)}:{int(x)}:{int(y)},scale={dw * 2}:{dh * 2}:flags=lanczos"
            pr = f"min(1,it/{z['ramp']:.3f})"; ez = f"({pr})*({pr})*(3-2*({pr}))"
            zexpr = f"1+{z['scale'] - 1:.4f}*{ez}" if z["mode"] == "smooth" else f"1+{z['scale'] - 1:.4f}*(1-{ez})"
            ch += f",zoompan=z='{zexpr}':x='(iw-iw/zoom)*{z['focus'][0]:.4f}':y='(ih-ih/zoom)*{z['focus'][1]:.4f}':d=1:s={dw}x{dh}:fps={fps}"
        else:
            x, y, w, h = seg_crop(s, 1.0)
            ch += f",crop={int(w)}:{int(h)}:{int(x)}:{int(y)},scale={dw}:{dh}:flags=lanczos"
        ch += footage_ff(s.get("footage"), ctx)
        if (dw, dh) != (W, H): ch += f",pad={W}:{H}:{dx}:{dy}:color=0x{bg}"
        lines.append(ch + f",setsar=1[z{i}]")
    lines.append("".join(f"[z{i}]" for i in range(len(segs))) + f"concat=n={len(segs)}:v=1:a=0,setsar=1[base]")
    return lines, "[base]", inputs

def footage_ff(f, ctx):
    """Footage treatments (style guide sec. 16): bw, blur (units), darken (0-1)."""
    if not f: return ""
    out = ""
    if f.get("bw"): out += ",hue=s=0"
    if f.get("invert"): out += ",negate"
    if f.get("blur"): out += f",gblur=sigma={float(f['blur']) * ctx.u:.2f}"
    if f.get("darken"): k = 1 - float(f["darken"]); out += f",colorchannelmixer=rr={k:.3f}:gg={k:.3f}:bb={k:.3f}"
    return out

def footage_pil(img, f, ctx):
    if not f: return img
    from PIL import ImageFilter, ImageEnhance, ImageOps
    if f.get("bw"): img = ImageOps.grayscale(img.convert("RGB")).convert("RGBA")
    if f.get("invert"): img = ImageOps.invert(img.convert("RGB")).convert("RGBA")
    if f.get("blur"): img = img.filter(ImageFilter.GaussianBlur(float(f["blur"]) * ctx.u))
    if f.get("darken"): img = ImageEnhance.Brightness(img).enhance(1 - float(f["darken"]))
    return img

def base_frame_pil(ctx, src_frame, t):
    s = ctx.seg_at(t); W, H = ctx.W, ctx.H
    canvas = Image.new("RGBA", (W, H), rgba(ctx.tk["bg"]))
    z = s.get("zoom")
    q = 1.0
    if z and z["mode"] in ("smooth", "out"):
        r = clamp((t - s["a"]) / z["ramp"]); q = r * r * (3 - 2 * r)
    x, y, w, h = seg_crop(s, q); dx, dy, dw, dh = [int(v) for v in s["dest"]]
    canvas.paste(footage_pil(src_frame.crop((int(x), int(y), int(x + w), int(y + h))).resize((dw, dh), Image.LANCZOS), s.get("footage"), ctx), (dx, dy))
    return canvas

def render(spec_path, out=None, draft=False, force=False, crf=18, keep=False):
    import time; T0 = time.time(); lap = lambda m: print(f"[mograph] {m} ({time.time() - T0:.1f}s)", flush=True)
    spec = load_spec(spec_path); ctx, els = build(spec, draft)
    issues = run_checks(ctx, els)
    if print_issues(issues) and not force: raise SystemExit("[mograph] fix the errors above (or --force to render anyway)")
    legibility_pass(ctx, els, spec); lap("legibility checked")
    out = out or spec.get("output") or os.path.splitext(spec["input"])[0] + ("_draft" if draft else "_edit") + ".mp4"
    out = out if os.path.isabs(out) else os.path.join(spec["_base_dir"], out)
    tmp = tempfile.mkdtemp(prefix="mograph_")
    print(f"[mograph] {ctx.W}x{ctx.H} @ {ctx.fps}fps | source {ctx.info['duration']:.1f}s -> output {ctx.duration:.1f}s "
          f"({len(ctx.tm.cuts)} cuts) | {len(els)} graphics | {len(ctx.segments)} camera segments", flush=True)
    src = apply_cuts(spec, ctx, tmp); lap("cuts applied")
    clips = render_all(els, tmp, ctx.fps)
    behind = [e for e in els if getattr(e, "behind", False)]
    if behind:
        seg = segmenter_for(ctx)
        for e in behind:
            if seg is None: e.behind = False; continue
            m = Matte(e, ctx); clips[m.idx] = render_matte(ctx, src, m, os.path.join(tmp, f"{m.idx}.mov"), seg); els = els + [m]
    lap("graphics rendered")
    lines, cur, seg_inputs = base_filters(ctx, src, 1); inputs = ["-i", src, *seg_inputs]; ni = 1 + len(ctx.segments)
    for k, e in enumerate(sorted(els, key=lambda e: (z_order(e), e.start))):
        inputs += ["-threads", "2", "-i", clips[e.idx]]
        lines.append(f"[{ni}:v]setpts=PTS-STARTPTS+{e.start:.4f}/TB[e{k}]"); ni += 1
        lines.append(f"{cur}[e{k}]overlay=x={int(round(e.x))}:y={int(round(e.y))}:eof_action=pass:format=auto[v{k}]"); cur = f"[v{k}]"
        if e.kind == "scene" and isinstance(e.comp, mg_editorial.InsetVideo):
            vx, vy, vw, vh = inset_info(e); st = float(e.comp.p.get("start_in", 0))
            inputs += ["-ss", f"{st:.3f}", "-i", ctx.path(e.comp.p["path"])]
            lines.append(f"[{ni}:v]fps={ctx.fps},scale={vw}:{vh},trim=duration={e.dur:.3f},setpts=PTS-STARTPTS+{e.start:.4f}/TB,"
                         f"format=rgba,fade=t=in:st={e.start:.3f}:d=0.2:alpha=1[i{k}]"); ni += 1
            lines.append(f"{cur}[i{k}]overlay=x={int(vx)}:y={int(vy)}:eof_action=pass:format=auto[vi{k}]"); cur = f"[vi{k}]"
    lines.append(f"{cur}format=yuv420p[vout]")
    fc = os.path.join(tmp, "graph.txt"); open(fc, "w").write(";\n".join(lines))
    au = spec.get("audio", {})
    af = ["-af", f"loudnorm=I={au.get('lufs', -16)}:TP=-1.5:LRA=11"] if au.get("normalize", True) and ctx.info["has_audio"] else []
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-nostats", *inputs, ffmpeg_fc_flag(), fc, "-map", "[vout]", "-map", "0:a?", *af,
           "-c:v", "libx264", "-preset", "ultrafast" if draft else "veryfast", "-crf", str(28 if draft else crf), "-threads", ENC_THREADS,
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-t", f"{ctx.duration:.3f}", "-movflags", "+faststart", out]
    if subprocess.run(cmd).returncode: raise SystemExit(f"final encode failed; graph kept at {fc}")
    lap("composited and encoded")
    if not keep: shutil.rmtree(tmp, ignore_errors=True)
    edl = write_edl(ctx, els, out, issues)
    print(f"[mograph] rendered {out}\n[mograph] edit decision list {edl}")
    qc(spec, ctx, els, out); lap("QC done")
    return out

# ============================================================================ EDL
def write_edl(ctx, els, out, issues):
    tm = ctx.tm; byid = {e.idx: e for e in els}; T = ctx.tk
    scenes = sorted(ctx.scenes, key=lambda s: s["start"]); rows = []; t = 0.0; gap_n = 0
    def spoken(a, b): return " ".join(w["word"] for w in ctx.words_src if a <= (w["start"] + w["end"]) / 2 < b and not tm.removed((w["start"] + w["end"]) / 2))
    def th_row(a, b):
        nonlocal gap_n; gap_n += 1
        return {"scene_id": f"talking_head_{gap_n:03d}", "source_start_s": round(a, 3), "source_end_s": round(b, 3),
                "output_start_s": round(tm.out(a), 3), "output_end_s": round(tm.out(b), 3), "spoken_text": spoken(a, b),
                "editorial_purpose": "Speaker carries the beat on camera.", "layout": "talking_head", "component": None, "content": {},
                "style": {"preset": ctx.spec.get("style", "executive_minimalist")}, "placement": {}, "animation": {},
                "assets": [], "caption_behavior": "show", "accuracy_notes": []}
    for s in scenes:
        if s["start"] - t > 0.3 and tm.out(s["start"]) - tm.out(t) > 0.3: rows.append(th_row(t, s["start"]))
        e = byid.get(s["scene_id"]); seg = ctx.seg_at((tm.out(s["start"]) + tm.out(s["end"])) / 2)
        anim = {}
        if e is not None:
            anim = {"entrance": T["reveal"] + " reveal, expo-out", "intro_s": e.intro, "outro_s": e.outro,
                    "transition": getattr(e, "trans", "fade"), "easing": "expo/cubic out in, cubic in out"}
            if getattr(e, "comp", None) is not None and e.comp.cue_list:
                anim["cues_output_s"] = [round(e.start + c, 3) for c in e.comp.cue_list]
        z = seg.get("zoom") if seg else None
        rows.append({
            "scene_id": s["scene_id"], "source_start_s": s["start"], "source_end_s": s["end"],
            "output_start_s": round(tm.out(s["start"]), 3), "output_end_s": round(tm.out(s["end"]), 3),
            "spoken_text": spoken(s["start"], s["end"]), "editorial_purpose": s.get("purpose", ""),
            "layout": s["layout"], "component": s.get("component"), "content": s.get("params", {}),
            "style": {"preset": ctx.spec.get("style", "executive_minimalist"), "bg": T["bg"], "panel": T["panel"], "accent": T["accent"],
                      "text": T["text"], "font_display": T["font_display"], "font_body": T["font_regular"]},
            "footage": s.get("footage"),
            "placement": {"box_px": [int(v) for v in e.box()] if e is not None else None,
                          "position": getattr(e, "auto_position", s.get("position")) if e is not None else None,
                          "frame": [ctx.W, ctx.H], "safe_zone": ctx.safe,
                          "speaker_crop_px": [int(v) for v in seg["crop"]] if seg else None, "speaker_dest_px": [int(v) for v in seg["dest"]] if seg else None,
                          "zoom": {"scale": z["scale"], "mode": z["mode"]} if z else None},
            "animation": anim,
            "assets": [x for x in [s.get("params", {}).get("path")] if x],
            "caption_behavior": s.get("caption_behavior") or ("hide" if s.get("component") in ("end_card", "cta") else "show"),
            "accuracy_notes": ([s["accuracy_notes"]] if s.get("accuracy_notes") else []) + s.get("_accuracy_auto", []) +
                              (["Simulated interface: illustrative, not real evidence or real engagement."] if s.get("component") in SIMULATED else []) +
                              (["Speaker matted over the graphic (subject segmentation)."] if s.get("behind_subject") else []) +
                              [i["message"] for i in issues if i["scene"] == s["scene_id"]],
        })
        t = max(t, s["end"])
    if ctx.info["duration"] - t > 0.3: rows.append(th_row(t, ctx.info["duration"]))
    edl = {"version": VERSION, "input": ctx.spec["input"], "output": out, "style": ctx.spec.get("style", "executive_minimalist"),
           "frame": {"width": ctx.W, "height": ctx.H, "fps": ctx.fps},
           "duration": {"source_s": round(ctx.info["duration"], 3), "output_s": round(ctx.duration, 3)},
           "cuts_source_s": [[round(a, 3), round(b, 3)] for a, b in tm.cuts],
           "captions": {"enabled": any(e.kind == "captions" for e in els), "band_px": [int(v) for v in ctx.caption_band] if ctx.caption_band else None},
           "scenes": rows, "issues": issues}
    p = os.path.splitext(out)[0] + ".edl.json"; json.dump(edl, open(p, "w"), indent=2); return p

# ============================================================================ stills & QC
def src_frame(path, t, w, h):
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", f"{max(0, t):.3f}", "-i", path, "-frames:v", "1", "-f", "rawvideo",
                          "-pix_fmt", "rgba", "-"], capture_output=True).stdout
    return Image.frombytes("RGBA", (w, h), raw[:w * h * 4]) if len(raw) >= w * h * 4 else Image.new("RGBA", (w, h), (40, 40, 40, 255))

def contact_sheet(paths, labels, out, vertical):
    th = 640 if vertical else 360
    ims = [Image.open(p) for p in paths]; ims = [im.resize((int(im.width * th / im.height), th)) for im in ims]
    cols = min(len(ims), 4 if vertical else 3); rows = math.ceil(len(ims) / cols)
    sh = Image.new("RGB", (cols * ims[0].width + (cols + 1) * 10, rows * (th + 10) + 10), (20, 20, 20)); d = ImageDraw.Draw(sh)
    lf = font("Inter-Bold.otf", 20)
    for k, im in enumerate(ims):
        x = 10 + (k % cols) * (im.width + 10); y = 10 + (k // cols) * (th + 10); sh.paste(im, (x, y))
        d.text((x + 8, y + 6), labels[k], font=lf, fill=(255, 235, 0), stroke_width=2, stroke_fill=(0, 0, 0))
    sh.save(out); return out

def stills(spec_path, times=None, outdir=None):
    spec = load_spec(spec_path); ctx, els = build(spec)
    outdir = outdir or os.path.join(spec["_base_dir"], "stills"); os.makedirs(outdir, exist_ok=True)
    if not times:  # default: ~1.2 s into every graphic + its midpoint
        times = sorted({round(min(e.start + 1.2, e.start + e.dur / 2), 2) for e in els if e.kind in ("scene", "lower_third", "callout")} |
                       {round(e.start + e.dur * 0.7, 2) for e in els if e.kind == "scene"})
    legibility_pass(ctx, els, spec)
    order = sorted(els, key=lambda e: (z_order(e), e.start)); paths = []
    seg = segmenter_for(ctx) if any(getattr(e, "behind", False) for e in els) else None
    for t in times:
        base = base_frame_pil(ctx, src_frame(spec["input"], ctx.tm.src(t), ctx.info["width"], ctx.info["height"]), t)
        clean = base.copy(); matted = False
        for e in order:
            if not getattr(e, "behind", False) and not matted and seg is not None and any(getattr(b, "behind", False) and b.start <= t < b.start + b.dur for b in els):
                seg.reset(); base.alpha_composite(Image.composite(clean, Image.new("RGBA", clean.size, (0, 0, 0, 0)), seg.mask(clean))); matted = True
            if e.start <= t < e.start + e.dur:
                base.alpha_composite(e.frame(t - e.start), (int(round(e.x)), int(round(e.y))))
                if e.kind == "scene" and isinstance(e.comp, mg_editorial.InsetVideo):
                    vx, vy, vw, vh = inset_info(e); ip = ctx.path(e.comp.p["path"]); ii = probe(ip)
                    fr = src_frame(ip, t - e.start + float(e.comp.p.get("start_in", 0)), ii["width"], ii["height"]).resize((vw, vh), Image.LANCZOS)
                    base.alpha_composite(fr, (int(vx), int(vy)))
        if not matted and seg is not None and any(getattr(b, "behind", False) and b.start <= t < b.start + b.dur for b in els):
            seg.reset(); base.alpha_composite(Image.composite(clean, Image.new("RGBA", clean.size, (0, 0, 0, 0)), seg.mask(clean)))
        p = os.path.join(outdir, f"still_{t:07.2f}s.png"); base.convert("RGB").save(p); paths.append(p)
    if len(paths) > 1: paths.append(contact_sheet(paths, [f"{t:.2f}s" for t in times], os.path.join(outdir, "contact_sheet.png"), ctx.vertical))
    for p in paths: print(p)
    return paths

def qc(spec, ctx, els, out):
    res = {"output": out, "checks": []}
    def chk(name, ok, detail=""): res["checks"].append({"check": name, "pass": bool(ok), "detail": detail})
    try: info = probe(out)
    except Exception as e: chk("output readable", False, str(e)); info = None
    if info:
        chk("duration matches edit", abs(info["duration"] - ctx.duration) < 0.2, f"{info['duration']:.2f}s vs {ctx.duration:.2f}s")
        chk("frame size", (info["width"], info["height"]) == (ctx.W, ctx.H), f"{info['width']}x{info['height']}")
        chk("audio present", info["has_audio"] or not ctx.info["has_audio"])
        if info["has_audio"]:
            e = subprocess.run(["ffmpeg", "-nostats", "-i", out, "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True).stderr
            I = re.findall(r"I:\s+(-?[\d.]+) LUFS", e); P = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", e)
            I = float(I[-1]) if I else None; P = float(P[-1]) if P else None
            chk("loudness in range (-20..-12 LUFS)", I is not None and -20 <= I <= -12, f"{I} LUFS")
            chk("no clipping (true peak <= -0.5 dBTP)", P is not None and P <= -0.5, f"{P} dBTP")
        b = subprocess.run(["ffmpeg", "-nostats", "-i", out, "-vf", "blackdetect=d=0.4:pix_th=0.06", "-an", "-f", "null", "-"], capture_output=True, text=True).stderr
        blacks = re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", b)
        chk("no unintended black frames", not blacks, ", ".join(f"{a}-{c}s" for a, c in blacks))
    sheet_dir = os.path.splitext(out)[0] + "_qc"; os.makedirs(sheet_dir, exist_ok=True); paths, labels = [], []
    for e in sorted([e for e in els if e.kind in ("scene", "lower_third", "callout")], key=lambda e: e.start):
        for t in (e.start + min(1.2, e.dur / 2), e.start + e.dur * 0.75):
            p = os.path.join(sheet_dir, f"f_{t:07.2f}.png")
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.3f}", "-i", out, "-frames:v", "1", p])
            if os.path.isfile(p): paths.append(p); labels.append(f"{e.idx} @{t:.1f}s")
    if paths: res["contact_sheet"] = contact_sheet(paths, labels, os.path.join(sheet_dir, "qc_contact_sheet.png"), ctx.vertical)
    res["unperformed"] = ["visual review of the contact sheet (look at it)", "compliance/regulatory approval (human)"] + \
                         (["face-aware layout (no face detector available)"] if not ctx.faces else [])
    p = os.path.splitext(out)[0] + ".qc.json"; json.dump(res, open(p, "w"), indent=2)
    for c in res["checks"]: print(f"  [{'PASS' if c['pass'] else 'FAIL'}] {c['check']} {c['detail']}")
    print(f"[mograph] QC report {p}" + (f"\n[mograph] QC contact sheet {res['contact_sheet']}" if paths else ""))
    return res

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("check"); a.add_argument("spec")
    a = sub.add_parser("stills"); a.add_argument("spec"); a.add_argument("--at"); a.add_argument("--out")
    a = sub.add_parser("render"); a.add_argument("spec"); a.add_argument("--out"); a.add_argument("--draft", action="store_true")
    a.add_argument("--force", action="store_true"); a.add_argument("--crf", type=int, default=18); a.add_argument("--keep", action="store_true")
    a = sub.add_parser("qc"); a.add_argument("spec"); a.add_argument("--video")
    args = ap.parse_args()
    if args.cmd == "check":
        spec = load_spec(args.spec); ctx, els = build(spec)
        for e in sorted(els, key=lambda e: e.start):
            print(f"  {str(e.idx):18} {e.kind:12} {e.start:7.2f}-{e.start + e.dur:7.2f}s  box={tuple(int(v) for v in e.box())}"
                  + (f"  pos={e.auto_position}" if getattr(e, "auto_position", None) else ""))
        print(f"  output {ctx.W}x{ctx.H}, {ctx.duration:.2f}s after {len(ctx.tm.cuts)} cuts (source {ctx.info['duration']:.2f}s); faces: {'yes' if ctx.faces else 'no'}")
        sys.exit(1 if print_issues(run_checks(ctx, els)) else 0)
    elif args.cmd == "stills": stills(args.spec, [float(x) for x in args.at.split(",")] if args.at else None, args.out)
    elif args.cmd == "render": render(args.spec, args.out, args.draft, args.force, args.crf, args.keep)
    elif args.cmd == "qc":
        spec = load_spec(args.spec); ctx, els = build(spec)
        qc(spec, ctx, els, args.video or spec.get("output") or os.path.splitext(spec["input"])[0] + "_edit.mp4")

if __name__ == "__main__":
    main()
