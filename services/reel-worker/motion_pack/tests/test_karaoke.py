"""#01 karaoke: reading the pipeline's words and cut list, mapping and grouping. No browser needed."""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest

from motion_pack import karaoke as K, templates as T


def W(w, s, e):
    return {"w": w, "s": s, "e": e}


class TimelineTests(unittest.TestCase):
    def test_no_cuts_keeps_times(self):
        ws = [W("a", 0.5, 0.8), W("b", 1.0, 1.3)]
        self.assertEqual(K.to_output(ws, None), ws)

    def test_cut_shifts_later_words_and_drops_cut_words(self):
        ws = [W("keep", 1.0, 1.4), W("gone", 2.1, 2.4), W("late", 3.5, 3.9)]
        out = K.to_output(ws, [[2.0, 3.0]])
        self.assertEqual([w["w"] for w in out], ["keep", "late"])
        self.assertEqual(out[0]["s"], 1.0)
        self.assertAlmostEqual(out[1]["s"], 2.5)
        self.assertAlmostEqual(out[1]["e"], 2.9)

    def test_overlapping_cuts_merge(self):
        out = K.to_output([W("x", 5.0, 5.2)], [[1, 2], [1.5, 3], [3.005, 3.5]])
        self.assertAlmostEqual(out[0]["s"], 2.5)

    def test_matches_editor_time_map(self):
        """Same answers as the motion-graphics editor's own TimeMap, when it is available."""
        import sys
        vendor = os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "vendor", "motion-graphics", "scripts")
        if not os.path.isdir(vendor):
            self.skipTest("editor scripts not present")
        sys.path.insert(0, os.path.abspath(vendor))
        try:
            from mg_core import TimeMap
        except Exception as e:  # noqa: BLE001
            self.skipTest(f"editor scripts not importable: {e}")
        cuts = [[1.2, 1.9], [4.0, 4.6], [4.55, 5.1], [8.0, 8.3]]
        tm = TimeMap(12.0, cuts)
        for t in (0.3, 1.0, 1.5, 2.5, 3.99, 4.3, 5.5, 7.9, 8.1, 9.0, 11.5):
            self.assertAlmostEqual(K.output_time(t, cuts), tm.out(t), places=3, msg=f"t={t}")


class PhraseTests(unittest.TestCase):
    def test_max_three_words_and_breaks(self):
        ws = [W("one", 0, .2), W("two", .25, .4), W("three", .45, .6), W("four", .65, .8),
              W("end.", .85, 1.0), W("next", 1.05, 1.2), W("after", 2.0, 2.2)]
        g = [[w["w"] for w in grp] for grp in K.phrases(ws)]
        self.assertEqual(g, [["one", "two", "three"], ["four", "end."], ["next"], ["after"]])

    def test_long_phrase_splits(self):
        ws = [W("slow", 0, 1.0), W("words", 1.1, 2.2)]
        self.assertEqual(len(K.phrases(ws)), 2)


class BlockedTests(unittest.TestCase):
    EDL = {"scenes": [
        {"output_start_s": 10, "output_end_s": 12, "caption_behavior": "hide", "layout": "full"},
        {"output_start_s": 3, "output_end_s": 5, "caption_behavior": "show", "layout": "overlay",
         "placement": {"box_px": [100, 1150, 800, 200]}},
        {"output_start_s": 6, "output_end_s": 8, "caption_behavior": "show", "layout": "overlay",
         "placement": {"box_px": [100, 200, 800, 300]}},
        {"output_start_s": 0, "output_end_s": 20, "layout": "talking_head", "placement": {}},
    ]}

    def test_spans(self):
        spans = K.blocked_spans(self.EDL, (1000, 1400))
        self.assertEqual(sorted(spans), [(3.0, 5.0), (10.0, 12.0)])

    def test_drop(self):
        groups = [[W("a", 1, 1.5)], [W("b", 4, 4.5)], [W("c", 6.5, 7)], [W("d", 11.8, 12.4)]]
        kept = K.drop_blocked(groups, [(3.0, 5.0), (10.0, 12.0)])
        self.assertEqual([g[0]["w"] for g in kept], ["a", "c"])


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.out = os.path.join(self.d, "take_effects.mp4")

    def tearDown(self):
        shutil.rmtree(self.d)

    def test_refuses_when_house_captions_on(self):
        with self.assertRaises(K.KaraokeError):
            K.plan(self.out, self.d, 10, (1080, 1920), captions_style="bold")

    def test_none_without_words(self):
        self.assertIsNone(K.plan(self.out, self.d, 10, (1080, 1920)))

    def test_reads_take_words_and_edl(self):
        json.dump([W("hello", 0.5, 0.9), W("cut", 2.2, 2.5), W("world.", 3.2, 3.6)],
                  open(os.path.join(self.d, "take_trim.words.json"), "w"))
        json.dump({"cuts_source_s": [[2.0, 3.0]], "scenes": []}, open(os.path.join(self.d, "take_effects.edl.json"), "w"))
        spec = K.plan(self.out, self.d, 10, (1080, 1920), params={"highlight": "#00E5FF"})
        self.assertEqual(spec["template"], "karaoke-captions")
        self.assertEqual(spec["duration"], 10)
        ws = spec["params"]["words"]
        self.assertEqual([w["w"] for w in ws], ["hello", "world."])
        self.assertAlmostEqual(ws[1]["s"], 2.2)
        self.assertEqual(spec["params"]["highlight"], "#00E5FF")
        # survives the input check unchanged
        self.assertEqual(T.clean_params("karaoke-captions", spec["params"])["words"][1]["g"], ws[1]["g"])

    def test_avoid_other_graphics(self):
        json.dump([W("one", 0.5, 0.9), W("two.", 1.0, 1.3), W("three", 2.5, 2.9), W("four.", 3.0, 3.3),
                   W("five", 6.0, 6.4)], open(os.path.join(self.d, "take_trim.words.json"), "w"))
        spec = K.plan(self.out, self.d, 10, (1080, 1920), avoid=[(2.0, 4.0)])
        self.assertEqual([w["w"] for w in spec["params"]["words"]], ["one", "two.", "five"])

    def test_prefers_editor_copy_of_words(self):
        json.dump([W("old", 0.5, 0.9)], open(os.path.join(self.d, "take_trim.words.json"), "w"))
        json.dump({"words": [{"word": "Editor", "start": 1.0, "end": 1.3}]}, open(os.path.join(self.d, "mg.words.json"), "w"))
        spec = K.plan(self.out, self.d, 10, (1080, 1920))
        self.assertEqual([w["w"] for w in spec["params"]["words"]], ["Editor"])

    def test_does_not_modify_pipeline_files(self):
        wp = os.path.join(self.d, "take_trim.words.json")
        ep = os.path.join(self.d, "take_effects.edl.json")
        json.dump([W("a", 0.5, 0.9)], open(wp, "w"))
        json.dump({"cuts_source_s": [], "scenes": []}, open(ep, "w"))
        before = {p: (open(p).read(), os.path.getmtime(p)) for p in (wp, ep)}
        K.plan(self.out, self.d, 10, (1080, 1920))
        self.assertEqual(before, {p: (open(p).read(), os.path.getmtime(p)) for p in (wp, ep)})


if __name__ == "__main__":
    unittest.main()
