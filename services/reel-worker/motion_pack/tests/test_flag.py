"""The feature flag and the worker hook: off means nothing changes; on never fails a job."""
from __future__ import annotations

import copy
import os
import shutil
import tempfile
import unittest
from unittest import mock

import motion_pack as MP

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, "..", "..", "server.py")


class FlagTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.res = {"output": os.path.join(self.d, "take_effects.mp4"), "metrics": {"steps": {"render": 1.0}}}
        self.opts = {"captions_style": "none", "motion_pack": {"graphics": [{"template": "name-tag", "start": 1}]}}

    def tearDown(self):
        shutil.rmtree(self.d)

    def test_off_by_default(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("MOTION_PACK_ENABLED", None)
            self.assertFalse(MP.enabled())
            before = copy.deepcopy(self.res)
            self.assertIs(MP.maybe_apply(self.res, self.opts, self.d), self.res)
            self.assertEqual(self.res, before)

    def test_flag_values(self):
        for v, want in [("1", True), ("true", True), ("ON", True), ("0", False), ("false", False), ("", False)]:
            with mock.patch.dict(os.environ, {"MOTION_PACK_ENABLED": v}):
                self.assertEqual(MP.enabled(), want, v)

    def test_on_but_not_requested(self):
        with mock.patch.dict(os.environ, {"MOTION_PACK_ENABLED": "1"}):
            before = copy.deepcopy(self.res)
            for opts in (None, {}, {"captions_style": "bold"}, {"motion_pack": "yes"}):
                self.assertEqual(MP.maybe_apply(self.res, opts, self.d), before)

    def test_errors_keep_the_normal_video(self):
        with mock.patch.dict(os.environ, {"MOTION_PACK_ENABLED": "1"}):
            # the output file does not exist, so probing/rendering fails
            res = MP.maybe_apply(self.res, self.opts, self.d)
            self.assertEqual(res["output"], os.path.join(self.d, "take_effects.mp4"))
            self.assertFalse(res["metrics"]["motion_pack"]["applied"])
            self.assertIn("error", res["metrics"]["motion_pack"])
            self.assertEqual(res["metrics"]["steps"], {"render": 1.0})

    def test_karaoke_refused_with_house_captions(self):
        with mock.patch.dict(os.environ, {"MOTION_PACK_ENABLED": "1"}), \
                mock.patch.object(MP.C, "probe", return_value=MP.C.VideoInfo(1080, 1920, 10, 30, True)):
            res = MP.maybe_apply(self.res, {"captions_style": "bold", "motion_pack": {"karaoke": True}}, self.d)
            self.assertIn("KaraokeError", res["metrics"]["motion_pack"]["error"])
            self.assertEqual(res["output"], self.res["output"])


class HookTests(unittest.TestCase):
    def test_single_guarded_hook_in_server(self):
        src = open(SERVER, encoding="utf-8").read()
        self.assertEqual(src.count("motion_pack"), 2)  # the import and the call, nothing else
        self.assertNotIn("\nimport motion_pack", src)  # never imported at module level
        hook = src[src.index("res = pipeline.process("):src.index('res["metrics"]["steps"]["download"]')]
        self.assertIn('os.environ.get("MOTION_PACK_ENABLED"', hook)


if __name__ == "__main__":
    unittest.main()
