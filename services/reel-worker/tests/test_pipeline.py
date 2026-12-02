"""Run: python -m unittest discover services/reel-worker/tests (no video libraries needed)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import pipeline  # noqa: E402

W = lambda w, s: {"w": w, "s": s, "e": s + 0.4}
WORDS = [W("Most", 0.3), W("people", 0.6), W("get", 0.9), W("Roth", 1.1), W("conversions", 1.4), W("wrong.", 2.0),
         W("You", 4.0), W("never", 6.9), W("have", 7.3), W("to", 7.5), W("convert", 7.7), W("everything", 8.1),
         W("Over", 11.0), W("10", 11.3), W("years,", 11.6), W("book", 14.2), W("a", 14.4), W("call.", 14.6)]


class Options(unittest.TestCase):
    def test_default_is_the_ai_edit(self):
        o = pipeline.Options.parse({})
        self.assertEqual((o.edit, o.captions_style, o.trim_pauses, o.effects), ("ai", "auto", True, []))

    def test_logo_link_is_refused(self):
        for e in ("logo-link", "logos", {"fx": "logo-link", "start": 0, "end": 2}):
            with self.assertRaisesRegex(pipeline.JobError, "logo-link"):
                pipeline.Options.parse({"effects": [e]})

    def test_unknown_or_unsafe_effects_are_refused(self):
        for e in ("orbit", "glass-widgets", {"fx": "tier-list"}, "grade:sepia"):
            with self.assertRaises(pipeline.JobError):
                pipeline.Options.parse({"effects": [e]})
        with self.assertRaises(pipeline.JobError):
            pipeline.Options.parse({"captions_style": "comic"})


class Placement(unittest.TestCase):
    def test_default_plan_is_captions_only(self):
        plan = pipeline.place_effects(WORDS, 16.0, pipeline.Options.parse({"edit": "captions"}))
        self.assertEqual(plan, [{"fx": "captions", "style": "shadow"}])  # the house caption style

    def test_effects_are_placed_from_the_words_without_overlapping(self):
        opts = pipeline.Options.parse({"captions_style": "bold", "effects": ["pop-word", "lean-in", "slow-push", "spotlight", "grade:warm"]})
        plan = pipeline.place_effects(WORDS, 16.0, opts)
        names = [d["fx"] for d in plan]
        self.assertEqual(names[0], "moody")  # the grade first
        self.assertEqual(names[-1], "captions")  # captions always last, on top
        for fx in ("slow-push", "pop-word", "lean-in", "spotlight"):
            self.assertIn(fx, names)
        pop = next(d for d in plan if d["fx"] == "pop-word")
        self.assertGreaterEqual(pop["start"], 3.5)  # after the opening push-in, not on top of it
        self.assertIn(pop["text"].lower(), [pipeline.clean(w["w"]).lower() for w in WORDS])

    def test_a_number_in_the_opening_is_the_big_word(self):
        words = WORDS[:6] + [W("$100,000", 4.6)] + WORDS[6:]
        plan = pipeline.place_effects(words, 16.0, pipeline.Options.parse({"effects": ["pop-word"]}))
        self.assertEqual(next(d for d in plan if d["fx"] == "pop-word")["text"], "$100,000")
        big = [(d["start"], d["end"]) for d in plan if d["fx"] in ("slow-push", "pop-word", "lean-in", "spotlight")]
        for i, a in enumerate(big):
            for b in big[i + 1:]:
                self.assertTrue(a[1] <= b[0] or b[1] <= a[0], f"{a} overlaps {b}")


class Planner(unittest.TestCase):
    def test_the_plan_is_cleaned_before_rendering(self):
        import planner
        raw = {
            "captions": "bold",
            "grade": "warm",
            "keywords": ["Roth", "views"],
            "effects": [
                {"fx": "split-headline", "start": 0.2, "end": 2.6, "text": "Most people|get Roth|wrong", "hl": "wrong"},
                {"fx": "pop-word", "start": 1.0, "end": 2.0, "text": "ROTH"},  # overlaps the first: dropped
                {"fx": "logo-link", "start": 3, "end": 5, "text": "anthropic|claude"},  # disabled
                {"fx": "tier-list", "start": 4, "end": 6, "title": "Best account?"},  # missing item: dropped
                {"fx": "checklist", "start": 6.5, "end": 9.5, "title": "Claude is editing", "text": "a::b|c::d"},  # brand: dropped
                {"fx": "cover-star", "start": 10, "end": 13, "text": "ROTH", "lines": "Convert a slice|Every year", "issue": "TAX ISSUE"},
                {"fx": "select-resize", "start": 13.2, "end": 14.6, "text": "1M views"},  # invented metric: dropped
                {"fx": "lean-in", "start": 14.7, "end": 15.9},  # past the end margin: trimmed
            ],
        }
        plan, kw, style = planner.clean_plan(raw, 16.0)
        names = [d["fx"] for d in plan]
        self.assertEqual(style, "bold")
        self.assertEqual(kw, ["Roth"])
        self.assertEqual(names[0], "moody")
        self.assertIn("split-headline", names)
        self.assertIn("cover-star", names)
        for gone in ("pop-word", "logo-link", "tier-list", "checklist", "select-resize"):
            self.assertNotIn(gone, names)
        for d in plan:
            self.assertLessEqual(d["end"], 16.0)


if __name__ == "__main__":
    unittest.main()
