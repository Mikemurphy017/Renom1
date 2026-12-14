"""The speaker stays full frame and the camera keeps moving (python -m unittest discover tests)."""
import os
import random
import sys
import unittest

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))
os.environ.setdefault("MOGRAPH_DIR", os.path.join(HERE, "..", "..", "..", "vendor", "motion-graphics"))
import mograph_engine as mg  # noqa: E402

PATHS = {"input": "/w/take.mp4", "output": "/w/out.mp4", "words": "/w/mg.words.json"}
SCENES = [
    {"scene_id": "jargon", "start": 15, "end": 20, "layout": "overlay", "component": "definition", "params": {"term": "RSU strategy"}},
    {"scene_id": "vest", "start": 22, "end": 29, "layout": "full_screen", "component": "number_decomposition", "params": {}},
]


def gaps(spec, dur):
    """Longest on-camera stretch with no camera move."""
    busy = sorted([(float(z["start"]), float(z["end"])) for z in spec["zooms"]] +
                  [(s["start"], s["end"]) for s in spec["scenes"] if s["layout"] == "full_screen"])
    t, worst = 0.0, 0.0
    for a, b in busy:
        worst = max(worst, a - t); t = max(t, b)
    return max(worst, dur - t)


class SpeakerStaysFullFrame(unittest.TestCase):
    def test_no_board_outside_grid_stack(self):
        raw = {"canvas": {"mode": "light", "y": 0.42, "width": 1.0}, "scenes": SCENES}
        for style in mg.ROTATION:
            self.assertNotIn("canvas", mg.sanitize(raw, style, "auto", PATHS, "9:16", dur=69), style)
        self.assertIn("canvas", mg.sanitize(raw, "grid_stack", "auto", PATHS, "9:16", dur=69))

    def test_rotation_never_picks_the_board_look(self):
        self.assertNotIn("grid_stack", mg.ROTATION)
        picks = {mg.choose_style(None, random.Random(i)) for i in range(200)}
        self.assertNotIn("grid_stack", picks)
        self.assertEqual(len(picks), len(mg.ROTATION))


class CameraKeepsMoving(unittest.TestCase):
    def test_a_spec_with_no_zooms_gets_them(self):
        spec = mg.sanitize({"scenes": SCENES}, "sage_proof", "auto", PATHS, "9:16", dur=69.2)
        self.assertGreaterEqual(len(spec["zooms"]), 8)
        self.assertLessEqual(gaps(spec, 69.2), mg.MOTION_GAP)
        modes = {z["mode"] for z in spec["zooms"]}
        self.assertTrue({"smooth", "cut", "out"} <= modes)   # zoom-ins and pull-backs, not one move
        for z in spec["zooms"]:
            self.assertTrue(0 <= z["start"] < z["end"] <= 69.2)

    def test_claudes_own_zooms_are_kept_and_not_doubled(self):
        zooms = [{"start": t, "end": t + 3, "scale": 1.2, "mode": "smooth"} for t in range(0, 69, 5)]
        spec = mg.sanitize({"scenes": SCENES, "zooms": zooms}, "sage_proof", "auto", PATHS, "9:16", dur=69)
        self.assertEqual(len(spec["zooms"]), len(zooms))

    def test_bad_zoom_entries_are_ignored(self):
        spec = mg.sanitize({"scenes": [], "zooms": ["x", {"start": "a"}]}, "sage_proof", "auto", PATHS, dur=20)
        self.assertTrue(all(isinstance(z, dict) and "mode" in z for z in spec["zooms"]))
        self.assertLessEqual(gaps(spec, 20), mg.MOTION_GAP)

    def test_short_or_unknown_duration_adds_nothing(self):
        self.assertEqual(mg.sanitize({"scenes": []}, "sage_proof", "auto", PATHS).get("zooms", []), [])


if __name__ == "__main__":
    unittest.main()
