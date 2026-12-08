"""Run: python -m unittest discover services/reel-worker/tests (no video libraries needed)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import director  # noqa: E402
import pipeline  # noqa: E402


def opts(**kw):
    return pipeline.Options.parse(kw)


def enforce(raw, **kw):
    return director.enforce(raw, "/w/take.mp4", "/w/mg.words.json", "/w/take_edit.mp4", opts(**kw), 30.0, lambda m: None)


class Engine(unittest.TestCase):
    def test_every_job_uses_the_motion_graphics_skill_by_default(self):
        self.assertEqual(opts().engine, "motion-graphics")
        self.assertEqual(opts(engine="reel-effects").engine, "reel-effects")
        with self.assertRaises(pipeline.JobError):
            opts(engine="something-else")

    def test_the_skill_is_vendored_and_its_instructions_are_used(self):
        self.assertTrue(director.available(), director.MG)
        prompt = director.system_prompt("full", "auto")
        self.assertIn("name: motion-graphics", prompt)
        for ref in director.REFERENCES:
            self.assertIn(f"references/{ref}", prompt)
        self.assertIn("renom_worker", prompt)
        self.assertIn("light edit", director.system_prompt("light", "auto"))
        self.assertIn('style "box"', director.system_prompt("full", "shadow"))
        self.assertIn("Captions are off", director.system_prompt("full", "none"))

    def test_falls_back_to_the_effects_recipe_when_the_skill_cant_run(self):
        calls = []
        orig_run, orig_fx = director.run, pipeline.process_effects
        try:
            director.run = lambda *a, **k: (_ for _ in ()).throw(director.DirectorError("ANTHROPIC_API_KEY isn't set"))
            pipeline.process_effects = lambda *a, **k: calls.append(1) or {"output": "x.mp4", "metrics": {"steps": {}}}
            orig_probe = pipeline.probe_duration
            pipeline.probe_duration = lambda p: 10.0
            logs = []
            res = pipeline.process("take.mp4", "/tmp", opts(), logs.append, lambda s: None)
        finally:
            director.run, pipeline.process_effects = orig_run, orig_fx
            pipeline.probe_duration = orig_probe
        self.assertEqual(calls, [1])
        self.assertEqual(res["metrics"]["engine"], "reel-effects")
        self.assertIn("ANTHROPIC_API_KEY", res["metrics"]["fallback"])


class Enforce(unittest.TestCase):
    def test_the_worker_owns_paths_format_and_approvals(self):
        s = enforce({"input": "/etc/passwd", "output": "/tmp/x.mp4", "format": {"aspect": "16:9"}, "approved_figures": ["30%"], "logo": True, "brand": {"logo": "l.png", "accent": "#123456"}, "style": "made-up"})
        self.assertEqual((s["input"], s["output"], s["words"]), ("take.mp4", "take_edit.mp4", "mg.words.json"))
        self.assertEqual(s["format"], {"aspect": "9:16"})
        self.assertNotIn("approved_figures", s)
        self.assertNotIn("logo", s)
        self.assertEqual(s["brand"], {"accent": "#123456"})
        self.assertEqual(s["style"], "executive_minimalist")
        self.assertEqual(s["tighten_pauses"], {"max_gap": 0.6, "keep": 0.3})

    def test_pauses_and_captions_follow_the_advisors_choice(self):
        s = enforce({"cuts": [[1, 2]], "tighten_pauses": {"max_gap": 1}}, trim_pauses=False, captions_style="none")
        self.assertNotIn("tighten_pauses", s)
        self.assertEqual(s["cuts"], [])
        self.assertIs(s["captions"], False)
        self.assertEqual(enforce({"captions": {"style": "strip"}}, captions_style="grey")["captions"]["style"], "plain")
        self.assertEqual(enforce({"captions": False})["captions"], {})  # captions stay on unless the advisor turns them off

    def test_bad_cuts_are_dropped(self):
        s = enforce({"cuts": [[1, 1.4], [5, 3], [2, 40], [-1, 0.5], "x", [10, 20]]})
        self.assertEqual(s["cuts"], [[1.0, 1.4]])

    def test_unsafe_scenes_are_dropped(self):
        scenes = [
            {"scene_id": "ok", "component": "kinetic_text", "params": {"text": "Taxes come first"}},
            {"scene_id": "img", "component": "image", "params": {"path": "x.png"}},
            {"scene_id": "logos", "component": "logos", "params": {"items": [{"path": "brand.png"}]}},
            {"scene_id": "hyp", "component": "counter", "hypothetical": True, "params": {"value": "30%"}},
            {"scene_id": "src", "component": "bar_chart", "data_source": "a website", "params": {}},
            {"scene_id": "brand", "component": "kinetic_text", "params": {"text": "Follow me on Instagram"}},
            {"scene_id": "promise", "component": "cards", "params": {"items": [{"title": "Guaranteed income"}]}},
            {"scene_id": "follow", "component": "follow_card", "params": {"name": "Jo", "avatar": "me.png"}},
            {"scene_id": "end", "component": "end_card", "params": {"headline": "Book a call"}},
        ]
        s = enforce({"scenes": scenes, "disclosures": [{"text": "Not advice"}, {"text": "As seen on YouTube"}]})
        self.assertEqual([x["scene_id"] for x in s["scenes"]], ["ok", "follow", "end"])
        self.assertNotIn("avatar", s["scenes"][1]["params"])
        self.assertIs(s["scenes"][2]["params"]["logo"], False)
        self.assertEqual(s["disclosures"], [{"text": "Not advice"}])

    def test_word_fixes_keep_every_entry_and_time(self):
        orig = [{"word": "see", "start": 0.1, "end": 0.2}, {"word": "FP", "start": 0.2, "end": 0.4}, {"word": "plan", "start": 0.5, "end": 0.7}]
        raw = {"words": [dict(w) for w in orig]}
        director.apply_fixes(raw, orig, [{"index": 1, "word": "CFP®"}, {"index": 9, "word": "x"}, {"index": 0, "word": ""}, {"index": 2, "word": "TikTok"}])
        self.assertEqual([w["word"] for w in raw["words"]], ["see", "CFP®", "plan"])
        self.assertEqual([w["start"] for w in raw["words"]], [0.1, 0.2, 0.5])
        director.apply_fixes(raw, orig, [])  # a later spec without fixes goes back to the transcript
        self.assertEqual(raw["words"][1]["word"], "FP")


if __name__ == "__main__":
    unittest.main()
