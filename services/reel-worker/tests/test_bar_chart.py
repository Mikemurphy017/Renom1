"""Render signed charts against a transparent background at several cue times."""
import os
import sys
import unittest
from types import SimpleNamespace

ROOT = os.path.join(os.path.dirname(__file__), "..", "..", "..")
MG = os.environ.get("MOGRAPH_DIR") or os.path.join(ROOT, "vendor", "motion-graphics")
sys.path.insert(0, os.path.join(MG, "scripts"))
try:
    from PIL import Image
    from mg_components import BarChart, SS, tokens_for
except ImportError:
    BarChart = None


@unittest.skipIf(BarChart is None, "requires the motion graphics dependencies")
class BarChartTest(unittest.TestCase):
    def render(self, orientation, time):
        data = [{"label": str(i), "value": x, "highlight": True} for i, x in enumerate([1, 0, -1])]
        ctx = SimpleNamespace(u=1 / SS, vertical=False, tk=tokens_for(None, {"accent": "#ff0000"}))
        chart = BarChart({"data": data, "orientation": orientation}, ctx, SimpleNamespace(dur=4))
        w, h = chart.measure(600, 500)
        frame = Image.new("RGBA", (int(w), int(h)))
        chart.draw(frame, 0, 0, time, 1)
        return chart, frame

    def test_horizontal_signed_lengths_and_zero(self):
        chart, frame = self.render("horizontal", 3)
        for i, expected in enumerate([(False, True), (False, False), (True, False)]):
            y = int((i + 1) * chart.rowh - 30)
            self.assertEqual(tuple(frame.getpixel((x, y))[:3] == (255, 0, 0) for x in (150, 450)), expected)

    def test_vertical_signed_lengths_and_zero(self):
        chart, frame = self.render("vertical", 3)
        for x, expected in zip((100, 300, 500), [(True, False), (False, False), (False, True)]):
            ys = [int(chart.value_h + chart.plot_h * p) for p in (0.25, 0.75)]
            self.assertEqual(tuple(frame.getpixel((x, y))[:3] == (255, 0, 0) for y in ys), expected)

    def test_later_rows_wait_for_their_cue(self):
        chart, frame = self.render("horizontal", 0.5)
        self.assertIsNotNone(frame.getbbox())
        self.assertLessEqual(frame.getbbox()[3], chart.rowh)
