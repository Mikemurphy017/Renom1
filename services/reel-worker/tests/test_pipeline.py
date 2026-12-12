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


class Clips(unittest.TestCase):
    def test_a_clip_range_and_vertical_shape_parse(self):
        o = pipeline.Options.parse({"clip": [62.5, 93], "aspect": "9:16"})
        self.assertEqual((o.clip_start, o.clip_end, o.aspect), (62.5, 93.0, "9:16"))
        self.assertEqual((pipeline.Options.parse({}).clip_start, pipeline.Options.parse({}).aspect), (None, "source"))

    def test_bad_ranges_and_shapes_are_refused(self):
        for c in ([10, 12], [-1, 30], [0, 400], ["a", 3], [5]):
            with self.assertRaises(pipeline.JobError):
                pipeline.Options.parse({"clip": c})
        with self.assertRaises(pipeline.JobError):
            pipeline.Options.parse({"aspect": "4:3"})

    @unittest.skipUnless(__import__("shutil").which("ffmpeg"), "needs ffmpeg")
    def test_cut_and_vertical_on_real_footage(self):
        import subprocess
        import tempfile
        d = tempfile.mkdtemp()
        src = os.path.join(d, "long.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=25:duration=20",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=20", "-shortest", "-pix_fmt", "yuv420p", src], check=True)
        clip = pipeline.cut_range(src, 5.0, 12.0, os.path.join(d, "clip.mp4"))
        self.assertAlmostEqual(pipeline.probe_duration(clip), 7.0, delta=0.15)
        tall = pipeline.vertical(clip, os.path.join(d, "tall.mp4"))
        self.assertEqual(pipeline.probe_size(tall), (1080, 1920))
        self.assertEqual(pipeline.vertical(tall, os.path.join(d, "again.mp4")), tall)  # already vertical: left alone


class Limits(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.dir = tempfile.mkdtemp()
        pipeline.start_clock(600)

    def test_a_step_that_runs_over_its_limit_is_stopped_with_an_error(self):
        import time
        logs = []
        t = time.time()
        with self.assertRaisesRegex(pipeline.JobTimeout, "took too long"):
            pipeline.run_tracked([sys.executable, "-c", "import time; time.sleep(60)"], logs.append, cwd=self.dir, limit=1.5)
        self.assertLess(time.time() - t, 10)
        self.assertTrue(any("started" in l for l in logs) and any("stopped after" in l for l in logs))

    def test_a_step_that_prints_a_lot_does_not_hang(self):
        # More than a pipe holds: with a pipe this blocked forever.
        logs = []
        pipeline.run_tracked([sys.executable, "-c", "import sys; [print('x' * 200) for _ in range(20000)]"], logs.append, cwd=self.dir, limit=60)
        self.assertTrue(any("finished after" in l for l in logs))
        self.assertEqual([f for f in os.listdir(self.dir) if f.startswith(".step-")], [])  # its log file is cleaned up

    def test_a_killed_step_says_memory(self):
        with self.assertRaisesRegex(pipeline.JobError, "out of memory"):
            pipeline.run_tracked([sys.executable, "-c", "import os, signal; os.kill(os.getpid(), signal.SIGKILL)"], lambda _l: None, cwd=self.dir)

    def test_no_step_starts_once_the_job_is_out_of_time(self):
        pipeline.start_clock(-1)
        with self.assertRaisesRegex(pipeline.JobTimeout, "stopped before"):
            pipeline.check_time("rendering")
        pipeline.start_clock(600)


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
        self.assertEqual(style, "shadow")  # the look sets the captions (cinematic by default)
        self.assertEqual(kw, ["Roth"])
        self.assertEqual(names[0], "moody")
        self.assertIn("split-headline", names)
        self.assertIn("cover-star", names)
        for gone in ("pop-word", "logo-link", "tier-list", "checklist", "select-resize"):
            self.assertNotIn(gone, names)
        for d in plan:
            self.assertLessEqual(d["end"], 16.0)


class NewEffects(unittest.TestCase):
    def test_renom_effects_are_planned_and_checked(self):
        import planner
        raw = {"effects": [
            {"fx": "question-bar", "start": 0.2, "end": 2.6, "text": "How much should I convert to a Roth?"},
            {"fx": "topic-chip", "start": 3.0, "end": 4.4, "text": "Taxes", "icon": "rocket"},
            {"fx": "slider-panel", "start": 5.0, "end": 7.5, "title": "Your plan", "text": "Years::ten"},  # no number said: dropped
            {"fx": "info-card", "start": 8.0, "end": 10.5, "label": "Tip", "title": "Convert a slice", "points": "Low brackets|Every year"},
            {"fx": "duo-words", "start": 11.0, "end": 13.0, "text": "BOOK|A CALL", "font": "comic", "outline": "true"},
        ]}
        plan, _, _ = planner.clean_plan(raw, 16.0)
        by = {d["fx"]: d for d in plan}
        self.assertNotIn("slider-panel", by)
        self.assertEqual(by["topic-chip"]["icon"], "dollar")
        self.assertEqual(by["duo-words"]["font"], "bold")
        self.assertIn("question-bar", by)
        self.assertIn("info-card", by)


class Variety(unittest.TestCase):
    def test_next_video_gets_a_different_look(self):
        import random
        import planner
        for seed in range(30):
            look = planner.choose_look({"looks": ["bold", "cinematic", "clean"]}, random.Random(seed))
            self.assertNotIn(look, ("bold", "cinematic", "clean"))
        self.assertGreater(len({planner.choose_look({}, random.Random(i)) for i in range(40)}), 4)

    def test_the_look_sets_colour_captions_and_accent(self):
        import planner
        raw = {"effects": [{"fx": "info-card", "start": 1, "end": 3, "title": "Convert a slice"}, {"fx": "moody", "grade": "bw"}]}
        plan, _, style = planner.clean_plan(raw, 16.0, "clean", WORDS)
        self.assertEqual(style, "pill")
        self.assertEqual([d for d in plan if d["fx"] == "moody"], [{"fx": "moody", "start": 0.0, "end": 16.0, "grade": "bright"}])
        self.assertEqual(next(d for d in plan if d["fx"] == "info-card")["color"], "2F80ED")

    def test_the_camera_keeps_moving_in_and_out(self):
        import random
        import planner
        words = [W(f"w{i}." if i % 6 == 5 else f"w{i}", i * 0.45) for i in range(66)]   # ~30 seconds, a line every 2.7 s
        for seed in range(5):
            plan, _, _ = planner.clean_plan({"effects": []}, 30.0, "bold", words, random.Random(seed))
            cams = sorted((d for d in plan if d["fx"] in planner.CAMERA), key=lambda d: d["start"])
            self.assertGreaterEqual(len(cams), 5)
            self.assertTrue({"punch-cut", "zoom-out", "lean-in"} & {d["fx"] for d in cams})
            edges = [0.0] + [x for d in cams for x in (d["start"], d["end"])] + [29.0]
            for a, b in zip(cams, cams[1:]):
                self.assertLessEqual(a["end"], b["start"])          # never two camera moves at once
            for i in range(0, len(edges) - 1, 2):
                self.assertLess(edges[i + 1] - edges[i], 6.0)        # never still for long


if __name__ == "__main__":
    unittest.main()
