"""Worker routing, placement safeguards and frame animation for Motion 19."""
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
os.environ.setdefault("MOGRAPH_DIR", str(ROOT / "vendor/motion-graphics"))
sys.path.insert(0, str(ROOT / "services/reel-worker"))
sys.path.insert(0, str(ROOT / "vendor/motion-graphics/scripts"))
import mograph_engine as engine
import pipeline

WORDS = [{"w": w, "s": i * 0.4, "e": i * 0.4 + 0.4} for i, w in enumerate("Your rate is 5%.".split())]


class Motion19Render(unittest.TestCase):
    def test_routing_without_a_provider(self):
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "", "REEL_ENGINE": "motion-graphics"}):
            for edit in ("ai", "light"):
                opts = pipeline.Options.parse({"motion19": True, "edit": edit, "effects": ["grade:film"]})
                self.assertTrue(pipeline.use_motion_graphics(opts, WORDS))
                self.assertFalse(pipeline.use_motion_graphics(opts, []))
            for raw in ({}, {"motion19": "true"}, {"motion19": True, "effects": ["pop-word"]},
                        {"motion19": True, "edit": "captions"}):
                self.assertFalse(pipeline.Options.parse(raw).motion19)

    def test_unsafe_card_is_dropped_before_render_without_calling_the_writer(self):
        with tempfile.TemporaryDirectory() as work, patch.object(engine, "Writer") as writer, \
                patch.object(engine, "check", side_effect=[[{"scene": "m19_0", "severity": "warn",
                                                            "message": "graphic covers 20% of the speaker's face"}], []]):
            (Path(work) / "mg.analysis.json").write_text("{}")
            metrics = engine.edit("in.mp4", WORDS, 8, work, "", {}, "none", "out.mp4",
                                  lambda s: None, lambda *a, **kw: 0, motion19=True, aspect="9:16")
            writer.assert_not_called()
            spec = json.loads((Path(work) / "mg.edit.json").read_text())
            self.assertFalse(spec["captions"])
            self.assertEqual(spec["approved_figures"], [])
            self.assertEqual(spec["format"], {"aspect": "9:16"})
            self.assertEqual(spec["scenes"], [])
            self.assertEqual((metrics["look"], metrics["plan"]), ("motion19", []))

    def test_cards_animate_and_fit_both_orientations(self):
        try:
            from mograph import Ctx
            from mg_components import SceneElement, COMPONENTS
        except ImportError:
            self.skipTest("needs the worker video libraries")
        for width, height in [(1920, 1080), (540, 960)]:
            ctx = Ctx({"_base_dir": "."}, {"width": width, "height": height, "fps": 30},
                      SimpleNamespace(out=lambda t: t, duration=5), None)
            ctx.caption_band = (0, height * .65, width, height * .78)
            for kind, label, text in [("metric", "Monthly expenses", "about $2,500"), ("step", "First", "check your coverage"),
                                      ("topic", "", "Retirement planning")]:
                scene = {"start": 0, "end": 3, "params": {"kind": kind, "label": label, "text": text}}
                card = SceneElement(ctx, scene, COMPONENTS["motion19"])
                left, top, right, bottom = card.box()
                self.assertTrue(0 <= left < right <= width and 0 <= top < bottom <= ctx.caption_band[1])
                self.assertIsNone(card.frame(0).getbbox())
                self.assertNotEqual(card.frame(.2).tobytes(), card.frame(1).tobytes())
                self.assertIsNotNone(card.frame(1).getbbox())
                self.assertIsNone(card.frame(3).getbbox())

    def test_story_marks_reach_the_renderer_and_portrait_captions_stay_above_the_graphic(self):
        try:
            import mograph
        except ImportError:
            self.skipTest("needs the worker video libraries")
        spoken = "Here are three steps. Gather records, set goals, and review progress."
        words = [dict(w=w, s=i*.4, e=(i+1)*.4) for i, w in enumerate(spoken.split())]
        captions = [dict(word=w["w"], start=w["s"], end=w["e"]) for w in words]
        info = dict(width=960, height=540, fps=30, duration=9)
        face = mograph.FaceTrack([(s, (.42, .17, .16, .36)) for s in range(10)])
        for vertical in (True, False):
            raw = engine.motion19_spec(words, 9, "full", None, vertical=vertical)
            spec = engine.sanitize(raw, "executive_minimalist", "auto",
                                   {"input": "clip.mp4", "words": captions, "_base_dir": "."},
                                   aspect="9:16" if vertical else "source")
            with patch.object(mograph, "probe", return_value=info), patch.object(mograph, "get_faces", return_value=face):
                ctx, els = mograph.build(spec, draft=True)
            [card] = [el for el in els if el.kind == "scene"]
            self.assertEqual(card.comp.cue_list, [words[i]["s"] for i in (4, 6, 9)])
            self.assertNotEqual(card.frame(1.45).tobytes(), card.frame(2.2).tobytes())
            if vertical:
                self.assertEqual(card.layout, "split_screen")
                [band] = [el for el in els if el.idx == "captions_split"]
                self.assertLessEqual(band.y + band.h, card.y)
                self.assertLessEqual(card.y + (card.ay + card.ch) / mograph.SS, ctx.safe_box()[3])
            else:
                self.assertEqual(card.layout, "overlay")
            self.assertFalse(mograph.inter(card.box(), ctx.face_box_out(card.start, card.start+card.dur)))

    def test_all_story_components_render_and_release_the_frame(self):
        try:
            from mograph import Ctx
            from mg_components import SceneElement, COMPONENTS
        except ImportError:
            self.skipTest("needs the worker video libraries")
        ctx = Ctx({"_base_dir": "."}, {"width": 960, "height": 540, "fps": 30},
                  SimpleNamespace(out=lambda t: t, duration=10), None)
        for kind, label, text, cues in (
                ("hook", "OUTREACH", "Why emails\nget ignored.", [3, 4]),
                ("messages", "YOUR MESSAGE", "Can we talk?\nAre you free for coffee?", [1, 3]),
                ("inbox", "THEIR INBOX", "Cold pitch\nUnknown sender", []),
                ("checklist", "Two\nsteps", "Open the file\nCheck the date", [2, 4]),
                ("calendar", "", "Your\ncalendar", []),
                ("curiosity", "", "Your\ncuriosity", []),
                ("door", "", "Make it about\nyour goals.", [])):
            with self.subTest(kind=kind):
                params = dict(kind=kind, label=label, text=text, cues=cues)
                card = SceneElement(ctx, dict(start=1, end=7, params=params), COMPONENTS["motion19_story"])
                self.assertIsNone(card.frame(0).getbbox())
                self.assertIsNotNone(card.frame(4).getbbox())
                self.assertIsNone(card.frame(6).getbbox())
                if cues:
                    self.assertNotEqual(card.frame(1.7).tobytes(), card.frame(4).tobytes())
