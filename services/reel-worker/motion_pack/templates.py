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
