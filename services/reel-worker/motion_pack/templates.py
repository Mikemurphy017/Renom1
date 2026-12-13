"""The Motion Pack catalog: which graphics exist and how each one behaves.

Every graphic is an HTML page in previews/ (see previews/lib/mp.js for the page contract).
`kind` says how it sits on a video:
  overlay    - a small element over the speaker (name tag, follow button, captions).
  fullframe  - a card that covers most of the frame for a few seconds (title slam, terminal).
"""
from __future__ import annotations

import os
from dataclasses import dataclass

HERE = os.path.dirname(os.path.abspath(__file__))
PREVIEWS = os.path.join(HERE, "previews")

ASPECTS: dict[str, tuple[int, int]] = {
    "9:16": (1080, 1920),
    "4:5": (1080, 1350),
    "1:1": (1080, 1080),
    "16:9": (1920, 1080),
}


@dataclass(frozen=True)
class Template:
    id: str          # composition id used by the page (data-composition-id)
    number: int
    file: str        # file name inside previews/
    title: str
    kind: str        # "overlay" | "fullframe"
    duration: float = 4.0

    @property
    def path(self) -> str:
        return os.path.join(PREVIEWS, self.file)


_T = [
    Template("karaoke-captions", 1, "01-karaoke-captions.html", "Karaoke captions", "overlay"),
    Template("follow-button", 2, "02-follow-button.html", "Follow button", "overlay"),
    Template("title-slam", 3, "03-title-slam.html", "Title slam", "fullframe"),
    Template("creator-card", 4, "04-creator-card.html", "Creator card", "overlay"),
    Template("stats-bento", 5, "05-stats-bento.html", "Stats bento", "fullframe"),
    Template("now-playing", 6, "06-now-playing.html", "Now playing", "overlay"),
    Template("before-after", 7, "07-before-after.html", "Before / after", "fullframe"),
    Template("comment-to-dm", 8, "08-comment-to-dm.html", "Comment to DM", "fullframe"),
    Template("timeline-edit", 9, "09-timeline-edit.html", "Timeline edit", "fullframe"),
    Template("name-tag", 10, "10-name-tag.html", "Name tag", "overlay"),
    Template("logo-draw", 11, "11-logo-draw.html", "Logo draw", "overlay"),
    Template("terminal-build", 12, "12-terminal-build.html", "Terminal build", "fullframe"),
]

TEMPLATES: dict[str, Template] = {t.id: t for t in _T}

# Inputs each graphic accepts and their type. Anything not listed is dropped before it reaches the
# page, so a job can never inject markup or settings a template does not expect.
#   text: short string   color: #rgb/#rrggbb   image: a LOCAL file (the customer's own picture)
#   number   texts: list of strings   colors: list of colours   records: list of small dicts
_S = "text"
PARAMS: dict[str, dict[str, str]] = {
    "karaoke-captions": {"text": _S, "words": "records", "highlight": "color", "textColor": "color",
                         "outline": "color", "position": _S},
    "follow-button": {"label": _S, "done": _S, "accent": "color"},
    "title-slam": {"words": "texts", "ink": "color", "accent": "color", "paper": "color"},
    "creator-card": {"handle": _S, "followers": _S, "followersLabel": _S, "label": _S, "accent": "color"},
    "stats-bento": {"stats": "records", "accent": "color", "series": "numbers"},
    "now-playing": {"title": _S, "artist": _S, "colors": "colors", "elapsed": "number", "total": "number",
                    "cover": "image"},
    "before-after": {"headline": _S, "brand": _S, "cta": _S, "beforeLabel": _S, "afterLabel": _S,
                     "colors": "colors"},
    "comment-to-dm": {"user": _S, "comment": _S, "reply": _S, "linkTitle": _S, "linkDomain": _S,
                      "accent": "color", "avatarColor": "color"},
    "timeline-edit": {"project": _S, "clips": "records"},
    "name-tag": {"name": _S, "title": _S, "avatar": "image", "initials": _S, "accent": "color",
                 "avatarColor": "color"},
    "logo-draw": {"letter": _S, "from": "color", "to": "color", "paper": "color"},
    "terminal-build": {"command": _S, "steps": "texts", "done": _S, "title": _S, "accent": "color", "ok": "color"},
}
RESERVED = {"aspect": "aspect", "bg": "bg", "duration": "number"}
MAX_TEXT = 120
MAX_ITEMS = 12
MAX_RECORDS = 3000  # a whole video's words for #01


class ParamError(ValueError):
    pass


def _color(v):
    import re
    v = str(v).strip()
    if not re.fullmatch(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})", v):
        raise ParamError(f"not a colour: {v!r}")
    return v


def _text(v):
    if isinstance(v, (dict, list)):
        raise ParamError("expected text")
    return str(v)[:MAX_TEXT]


def _number(v):
    import math
    f = float(v)
    if not math.isfinite(f):
        raise ParamError("expected a number")
    return f


def _image(v):
    """Only a picture already on this machine (the customer's own upload, fetched by the worker).
    Remote URLs are refused: the renderer never goes to the internet."""
    v = str(v).strip()
    if not v:
        return ""
    if v.startswith("data:image/"):
        return v
    path = v[7:] if v.startswith("file://") else v
    if "://" in path or not os.path.isabs(path) or not os.path.isfile(path):
        raise ParamError("image must be a local file")
    from urllib.parse import quote
    return "file://" + quote(path)


def _record(v):
    if not isinstance(v, dict):
        raise ParamError("expected an object")
    out = {}
    for k, x in list(v.items())[:12]:
        if isinstance(x, bool) or x is None:
            out[str(k)] = x
        elif isinstance(x, (int, float)):
            out[str(k)] = _number(x)
        else:
            out[str(k)] = _text(x)
    return out


_CHECK = {
    "text": _text, "color": _color, "image": _image, "number": _number,
    "texts": lambda v: [_text(x) for x in _list(v)],
    "colors": lambda v: [_color(x) for x in _list(v)],
    "numbers": lambda v: [_number(x) for x in _list(v, 400)],
    "records": lambda v: [_record(x) for x in _list(v, MAX_RECORDS)],
    "aspect": lambda v: v if v in ASPECTS else (_ for _ in ()).throw(ParamError(f"bad aspect {v!r}")),
    "bg": lambda v: v if v in ("none", "scene") else (_ for _ in ()).throw(ParamError(f"bad bg {v!r}")),
}


def _list(v, limit=MAX_ITEMS):
    if not isinstance(v, (list, tuple)):
        raise ParamError("expected a list")
    return list(v)[:limit]


def clean_params(t: "Template | str", params: dict | None) -> dict:
    """Keep only the inputs `t` understands, checked and trimmed. Raises ParamError on a bad value."""
    t = t if isinstance(t, Template) else get(t)
    spec = {**PARAMS.get(t.id, {}), **RESERVED}
    out = {}
    for k, v in (params or {}).items():
        kind = spec.get(k)
        if kind is None or v is None:
            continue
        try:
            out[k] = _CHECK[kind](v)
        except (ParamError, TypeError, ValueError) as e:
            raise ParamError(f"{t.id}.{k}: {e}") from None
    return out


def get(template_id: str) -> Template:
    """Look a graphic up by id ("name-tag"), number ("10", 10) or file stem ("10-name-tag")."""
    key = str(template_id).strip().lower()
    if key in TEMPLATES:
        return TEMPLATES[key]
    for t in _T:
        if key in (str(t.number), f"{t.number:02d}", t.file[:-5]):
            return t
    raise KeyError(f"unknown motion pack graphic: {template_id!r}")


def nearest_aspect(width: int, height: int) -> str:
    """The supported aspect closest to a frame's shape (compared on log ratio)."""
    import math
    r = math.log(width / height)
    return min(ASPECTS, key=lambda a: abs(math.log(ASPECTS[a][0] / ASPECTS[a][1]) - r))
