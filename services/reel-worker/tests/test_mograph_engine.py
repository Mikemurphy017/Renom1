"""Run: python -m unittest discover services/reel-worker/tests (no video libraries or API key needed)."""
import os
import random
import sys
import unittest

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))
os.environ.setdefault("MOGRAPH_DIR", os.path.join(HERE, "..", "..", "..", "vendor", "motion-graphics"))
import mograph_engine as mg  # noqa: E402
import pipeline  # noqa: E402

PATHS = {"input": "/w/take.mp4", "output": "/w/out.mp4", "words": "/w/mg.words.json"}
RAW = {
    "input": "/etc/passwd", "output": "../x.mp4", "words": "other.json", "format": "16:9",
    "style": "grid_stack", "logo": {"path": "logo.png"}, "brand": {"accent": "#2F80ED", "logo": "brand.png"},
    "approved_figures": ["47%"], "captions": {"style": "strip"}, "audio": {"music": "song.mp3"},
    "scenes": [
        {"scene_id": "hook", "start": 0, "end": 3, "layout": "overlay", "component": "kinetic_text", "params": {"text": "Stop guessing"}, "zoom": {"scale": 1.2, "mode": "out"}},
        {"scene_id": "pic", "start": 3, "end": 5, "layout": "overlay", "component": "image", "params": {"path": "x.png"}},
        {"scene_id": "proof", "start": 5, "end": 7, "layout": "overlay", "component": "proof_frame", "params": {}},
        {"scene_id": "plat", "start": 7, "end": 9, "layout": "overlay", "component": "kinetic_text", "params": {"text": "Follow me on Instagram"}},
        {"scene_id": "stat", "start": 9, "end": 11, "layout": "full_screen", "component": "counter", "params": {"value": "40%"}, "data_source": "a blog"},
        {"scene_id": "dark moment", "start": "11", "end": "14", "layout": "talking_head", "footage": {"bw": True, "path": "b-roll.mp4"}},
        {"scene_id": "bad", "start": "soon", "end": 16, "layout": "talking_head"},
    ],
}


class Sanitize(unittest.TestCase):
    def test_vertical_shorts_get_the_9x16_format(self):
        self.assertEqual(mg.sanitize(RAW, "grid_stack", "auto", PATHS, "9:16")["format"], {"aspect": "9:16"})
        self.assertNotIn("format", mg.sanitize(RAW, "grid_stack", "auto", PATHS))
        self.assertIn("vertical 9:16", mg.first_prompt([{"w": "Hi", "s": 0, "e": 0.3}], 30, "Ann", "grid_stack", {}, None, "full", "9:16"))

    def setUp(self):
        self.spec = mg.sanitize(RAW, "executive_minimalist", "auto", PATHS)

    def test_paths_and_figures_are_renoms(self):
        s = self.spec
        self.assertEqual((s["input"], s["output"], s["words"]), (PATHS["input"], PATHS["output"], PATHS["words"]))
        self.assertEqual(s["approved_figures"], [])
        for k in ("logo", "audio", "format"):
            self.assertNotIn(k, s)
        self.assertEqual(s["brand"], {"accent": "#2F80ED"})

    def test_the_rotation_picks_the_style(self):
        self.assertEqual(self.spec["style"], "executive_minimalist")

    def test_no_outside_media_platforms_or_sourced_figures(self):
        ids = [x["scene_id"] for x in self.spec["scenes"]]
        self.assertEqual(ids, ["hook", "dark_moment"])
        self.assertEqual(self.spec["scenes"][1]["footage"], {"bw": True})
        self.assertEqual(self.spec["scenes"][1]["start"], 11.0)
        self.assertEqual(self.spec["scenes"][0]["zoom"]["mode"], "out")

    def test_caption_choice_wins(self):
        self.assertEqual(mg.sanitize(RAW, "sage_proof", "none", PATHS)["captions"], False)
        self.assertEqual(mg.sanitize(RAW, "sage_proof", "pill", PATHS)["captions"]["style"], "box")
        # Claude's own caption block (style, size, position ...) never survives: the house standard does
        self.assertEqual(self.spec["captions"], {"style": "highlight"})

    def test_captions_are_always_on_and_keep_one_identity(self):
        raw = dict(RAW, captions=False)
        self.assertEqual(mg.sanitize(raw, "sage_proof", "auto", PATHS)["captions"], {"style": "highlight"})
        raw = dict(RAW, captions={"style": "box", "size": 30, "position": 0.2, "color": "#000", "font": "x.ttf"})
        self.assertEqual(mg.sanitize(raw, "executive_minimalist", "auto", PATHS)["captions"], {"style": "highlight"})
        # each look's own caption system: the editorial bar and the board captions stay for every option
        self.assertEqual(mg.caption_spec("contextual_editorial", "bold"), {"style": "strip"})
        self.assertEqual(mg.caption_spec("grid_stack", "clean"), {"style": "stack"})
        self.assertEqual(mg.caption_spec("cinematic_editorial", "auto"), {"style": "plain"})
        self.assertEqual(mg.caption_spec("high_retention_social", "grey"), {"style": "plain"})
        self.assertEqual(mg.caption_spec("financial_intelligence", "shadow", ["Roth IRA", ""]), {"style": "highlight", "keywords": ["Roth IRA"]})

    def test_caption_behavior_survives(self):
        raw = dict(RAW, scenes=[{"scene_id": "end", "start": 1, "end": 3, "layout": "full_screen", "component": "end_card", "caption_behavior": "hide"}])
        self.assertEqual(mg.sanitize(raw, "executive_minimalist", "auto", PATHS)["scenes"][0]["caption_behavior"], "hide")

    def test_check_reads_info_lines(self):
        m = mg.ISSUE.match("  [INFO ] captions: 2 of 40 caption phrases are on screen under 0.5s")
        self.assertEqual((m.group(1).strip(), m.group(2)), ("INFO", "captions"))
        notes = mg.caption_notes([{"severity": "warn", "scene": "captions", "message": "3 of 90 spoken words have no caption"},
                                  {"severity": "warn", "scene": "s1", "message": "graphic covers 20% of the face"}])
        self.assertEqual(notes, ["warn: 3 of 90 spoken words have no caption"])


class Style(unittest.TestCase):
    def test_rotation_skips_the_last_three(self):
        recent = {"looks": ["sage_proof", "grid_stack", "cinematic_editorial", "executive_minimalist"]}
        got = {mg.choose_style(recent, random.Random(i)) for i in range(60)}
        self.assertTrue(got)
        self.assertFalse(got & {"sage_proof", "grid_stack", "cinematic_editorial"})
        self.assertGreaterEqual(len({mg.choose_style(None, random.Random(i)) for i in range(60)}), 6)

    def test_prompt_carries_the_skill_and_renom_rules(self):
        self.assertTrue(mg.available())
        p = mg.system_prompt()
        self.assertIn("approved_figures is always empty", p)
        self.assertIn("scene_id", p)


class Checks(unittest.TestCase):
    def test_issue_lines_parse(self):
        m = mg.ISSUE.match("  [ERROR] steps: figure '47%' is not in the transcript")
        self.assertEqual((m.group(1), m.group(2), m.group(3)), ("ERROR", "steps", "figure '47%' is not in the transcript"))
        self.assertTrue(mg.needs_revision([{"severity": "warn", "scene": "hook", "message": "graphic covers 49% of the speaker's face"}]))
        self.assertFalse(mg.needs_revision([{"severity": "warn", "scene": "x", "message": "10 words on screen"}]))

    def test_engine_choice(self):
        words = [{"w": "hi", "s": 0, "e": 0.3}]
        os.environ["ANTHROPIC_API_KEY"] = "test"
        try:
            self.assertTrue(pipeline.use_motion_graphics(pipeline.Options.parse({"effects": ["grade:film"]}), words))
            self.assertFalse(pipeline.use_motion_graphics(pipeline.Options.parse({"effects": ["pop-word"]}), words))
            self.assertFalse(pipeline.use_motion_graphics(pipeline.Options.parse({"edit": "captions"}), words))
            self.assertFalse(pipeline.use_motion_graphics(pipeline.Options.parse({}), []))
            os.environ["REEL_ENGINE"] = "effects"
            self.assertFalse(pipeline.use_motion_graphics(pipeline.Options.parse({}), words))
        finally:
            os.environ.pop("ANTHROPIC_API_KEY")
            os.environ.pop("REEL_ENGINE", None)


if __name__ == "__main__":
    unittest.main()
