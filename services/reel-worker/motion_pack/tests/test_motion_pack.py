"""Motion Pack tests. Fast ones always run; the browser render runs only when Playwright and
Chromium are installed (MOTION_PACK_RENDER_TESTS=1 forces it on and fails if they are missing)."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest

from motion_pack import apply, composite as C, templates as T


def _have_browser() -> bool:
    try:
        import playwright  # noqa: F401
    except ImportError:
        return False
    return True


def _make_video(path, w, h, secs=6):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=0x2a3d66:s={w}x{h}:r=30",
                    "-f", "lavfi", "-i", "sine=f=440:sample_rate=48000", "-t", str(secs),
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", path], check=True)


class CatalogTests(unittest.TestCase):
    def test_twelve_templates_with_files(self):
        self.assertEqual(len(T.TEMPLATES), 12)
        for t in T.TEMPLATES.values():
            self.assertTrue(os.path.exists(t.path), t.path)
            self.assertIn(t.kind, ("overlay", "fullframe"))

    def test_lookup_by_id_number_and_stem(self):
        self.assertEqual(T.get("name-tag").number, 10)
        self.assertEqual(T.get(10).id, "name-tag")
        self.assertEqual(T.get("01").id, "karaoke-captions")
        self.assertEqual(T.get("12-terminal-build").id, "terminal-build")
        with self.assertRaises(KeyError):
            T.get("nope")

    def test_nearest_aspect(self):
        self.assertEqual(T.nearest_aspect(1080, 1920), "9:16")
        self.assertEqual(T.nearest_aspect(720, 1280), "9:16")
        self.assertEqual(T.nearest_aspect(3840, 2160), "16:9")
        self.assertEqual(T.nearest_aspect(1080, 1350), "4:5")
        self.assertEqual(T.nearest_aspect(1000, 1000), "1:1")

    def test_pages_load_nothing_from_the_internet(self):
        for t in T.TEMPLATES.values():
            with open(t.path, encoding="utf-8") as f:
                src = f.read()
            for bad in ("http://", "https://", "//fonts.", "//cdn"):
                self.assertNotIn(bad, src.replace("http://www.w3.org/2000/svg", ""), f"{t.file}: {bad}")


class ParamTests(unittest.TestCase):
    def test_every_graphic_has_an_input_list(self):
        self.assertEqual(set(T.PARAMS), set(T.TEMPLATES))

    def test_unknown_inputs_dropped_and_text_trimmed(self):
        out = T.clean_params("name-tag", {"name": "A" * 500, "onload": "x", "accent": "#fff", "aspect": "9:16"})
        self.assertEqual(set(out), {"name", "accent", "aspect"})
        self.assertEqual(len(out["name"]), T.MAX_TEXT)

    def test_bad_values_refused(self):
        for tid, params in [("name-tag", {"accent": "red;}"}), ("name-tag", {"avatar": "https://example.com/a.png"}),
                            ("name-tag", {"avatar": "relative/a.png"}), ("title-slam", {"words": "SAVE"}),
                            ("stats-bento", {"stats": [1, 2]}), ("name-tag", {"aspect": "2:1"}),
                            ("now-playing", {"elapsed": "nan"})]:
            with self.assertRaises(T.ParamError, msg=f"{tid} {params}"):
                T.clean_params(tid, params)

    def test_local_image_becomes_file_url(self):
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, "me photo.png")
            open(p, "wb").close()
            self.assertEqual(T.clean_params("name-tag", {"avatar": p})["avatar"], "file://" + p.replace(" ", "%20"))
        finally:
            shutil.rmtree(d)


class CompositePlanTests(unittest.TestCase):
    def test_plan_size(self):
        self.assertEqual(C.plan_size(C.VideoInfo(1080, 1920, 10, 30, True)), ("9:16", 1.0))
        self.assertEqual(C.plan_size(C.VideoInfo(720, 1280, 10, 30, True)), ("9:16", 0.667))
        self.assertEqual(C.plan_size(C.VideoInfo(3840, 2160, 10, 30, True)), ("16:9", 2.0))

    def test_filter_graph_times_and_chaining(self):
        info = C.VideoInfo(1920, 1080, 10, 30, True)
        g = C.filter_graph(info, [C.Placement("a.mov", 1.5, 4.0), C.Placement("b.mov", 6, 4.0)])
        self.assertIn("setpts=PTS-STARTPTS+1.500/TB[g1]", g)
        self.assertIn("between(t,1.500,5.500)", g)
        self.assertIn("[v1][g2]overlay", g)
        self.assertTrue(g.endswith("[v2]format=yuv420p[vout]"))

    def test_strip_placement(self):
        # a 1080x1920 layout strip at y=1010 on a 720x1280 video: scaled by 2/3 and moved to y≈673
        info = C.VideoInfo(720, 1280, 10, 30, True)
        g = C.filter_graph(info, [C.Placement("k.mov", 0, 10, layout=(1080, 1920), box=(0, 1010, 1080, 438))])
        self.assertIn("scale=w=720:h=292", g)
        self.assertIn("overlay=x=0:y=673", g)

    def test_render_box(self):
        from motion_pack import render as R
        self.assertEqual(R._box(None, 1080, 1920, 1), (0, 0, 1080, 1920))
        self.assertEqual(R._box({"x": -5, "y": 1800, "w": 2000, "h": 400}, 1080, 1920, 1), (0, 1800, 1080, 120))
        self.assertEqual(R._box({"x": 0, "y": 0, "w": 4, "h": 4}, 1080, 1920, 1), (0, 0, 1080, 1920))
        self.assertEqual(R._box({"y": 3}, 1080, 1920, 1), (0, 0, 1080, 1920))

    def test_probe(self):
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, "v.mp4")
            _make_video(p, 640, 360, 2)
            i = C.probe(p)
            self.assertEqual((i.width, i.height, round(i.fps)), (640, 360, 30))
            self.assertTrue(i.has_audio)
            self.assertAlmostEqual(i.duration, 2.0, delta=0.1)
        finally:
            shutil.rmtree(d)


@unittest.skipUnless(os.environ.get("MOTION_PACK_RENDER_TESTS") == "1" or _have_browser(),
                     "Playwright not installed")
class EndToEndTests(unittest.TestCase):
    def test_name_tag_on_video(self):
        d = tempfile.mkdtemp()
        try:
            src, out = os.path.join(d, "in.mp4"), os.path.join(d, "out.mp4")
            _make_video(src, 960, 540, 6)
            apply(src, [{"template": "name-tag", "start": 1.0,
                         "params": {"name": "Alex Morgan", "title": "Financial Advisor"}}], out, d)
            a, b = C.probe(src), C.probe(out)
            self.assertEqual((a.width, a.height, round(a.fps), a.has_audio), (b.width, b.height, round(b.fps), b.has_audio))
            self.assertAlmostEqual(a.duration, b.duration, delta=0.05)
            mov = os.path.join(d, "mp_00_name-tag.mov")
            pix = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries",
                                  "stream=pix_fmt", "-of", "csv=p=0", mov], capture_output=True, text=True).stdout
            self.assertTrue(pix.strip().startswith("yuva"), pix)
        finally:
            shutil.rmtree(d)


@unittest.skipUnless(os.environ.get("MOTION_PACK_RENDER_TESTS") == "1" or _have_browser(),
                     "Playwright not installed")
class KaraokeEndToEndTests(unittest.TestCase):
    def test_karaoke_strip_on_video(self):
        import json
        from motion_pack import karaoke as K
        d = tempfile.mkdtemp()
        try:
            out = os.path.join(d, "take_effects.mp4")
            _make_video(out, 540, 960, 3)
            json.dump([{"w": "Plan", "s": 0.3, "e": 0.6}, {"w": "ahead.", "s": 0.7, "e": 1.1},
                       {"w": "Start", "s": 1.6, "e": 1.9}, {"w": "today.", "s": 2.0, "e": 2.4}],
                      open(os.path.join(d, "take_trim.words.json"), "w"))
            spec = K.plan(out, d, 3.0, (540, 960))
            res = os.path.join(d, "k.mp4")
            apply(out, [spec], res, os.path.join(d, "mp"))
            mov = os.path.join(d, "mp", "mp_00_karaoke-captions.mov")
            dims = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height",
                                   "-of", "csv=p=0", mov], capture_output=True, text=True).stdout.strip().split(",")
            self.assertLess(int(dims[1]), 960 // 2, "only the caption strip is rendered")
            self.assertAlmostEqual(C.probe(res).duration, 3.0, delta=0.05)
        finally:
            shutil.rmtree(d)


if __name__ == "__main__":
    unittest.main()
