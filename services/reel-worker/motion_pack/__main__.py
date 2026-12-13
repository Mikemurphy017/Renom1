"""Command line for trying graphics by hand.

  python -m motion_pack list
  python -m motion_pack render name-tag out.mov --aspect 16:9 --scale 1 --param name="Alex Morgan"
  python -m motion_pack apply in.mp4 out.mp4 --graphic name-tag@1.5 --param name="Alex Morgan"
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile

from . import apply, render as R, templates as T


def _params(pairs: list[str]) -> dict:
    out = {}
    for p in pairs or []:
        k, _, v = p.partition("=")
        try:
            out[k] = json.loads(v)
        except ValueError:
            out[k] = v
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="motion_pack")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    r = sub.add_parser("render")
    r.add_argument("template")
    r.add_argument("out")
    r.add_argument("--aspect")
    r.add_argument("--scale", type=float, default=1.0)
    r.add_argument("--fps", type=int, default=30)
    r.add_argument("--bg", choices=["none", "scene"])
    r.add_argument("--param", action="append")
    a = sub.add_parser("apply")
    a.add_argument("src")
    a.add_argument("out")
    a.add_argument("--graphic", action="append", required=True, help="template@start_seconds")
    a.add_argument("--param", action="append")
    a.add_argument("--work")
    args = ap.parse_args(argv)

    if args.cmd == "list":
        for t in T.TEMPLATES.values():
            print(f"{t.number:02d}  {t.id:18s} {t.kind:9s} {t.title}")
        return 0
    if args.cmd == "render":
        res = R.render(args.template, args.out, params=_params(args.param), aspect=args.aspect,
                       scale=args.scale, fps=args.fps, bg=args.bg, log=print)
        print(json.dumps(res.__dict__))
        return 0
    specs = []
    for g in args.graphic:
        name, _, start = g.partition("@")
        specs.append({"template": name, "start": float(start or 0), "params": _params(args.param)})
    work = args.work or tempfile.mkdtemp(prefix="motion_pack_")
    apply(args.src, specs, args.out, work, log=print)
    print(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
