# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Where the row of buttons of a window stands (above or at the left), what of a window hides, and the file that remembers it.

No Qt here. The windows that show a picture put the row where the picture is seen larger. All others follow the rule of Fullseye Studio for
its panels, ``studio_panels.strip_side``: it is asked there when such a window opens, and never for a picture (Studio takes 10 ms to load)."""
from __future__ import annotations

import json
import os

SIDES = ("auto", "top", "bottom", "left", "right")               # by itself only top or left; the others when the person says so
SHOWS = ("always", "near")                                       # near: hidden like the task bar of Windows until the mouse is at its edge
LIST_SIDES = ("bottom", "top", "left", "right")                # the small pictures of the last results
LIST_SHOWS = ("auto", "always", "near")                          # auto: when there are two or more
CORNERS = ("top_right", "top_left", "bottom_right", "bottom_left")   # the cube of a 3-D window
GAIN = 10                                                        # the longer side of the picture must grow by so many pixels before the row moves
EDGE, AWAY = 16, 12                                              # the row comes this close to its edge; it stays until the mouse is this far off it
LINE = 4                                                         # what is seen of a hidden row
WAIT = 150                                                       # ms at the edge before something comes
LEAVE, PEEK, TOUCH, NEWS = 500, 2000, 4000, 1500                 # ms: after the mouse has left; in a new window; after a touch; a new hidden picture

#: How each kind of window decides. "picture": by the proportions of what it shows (its pane has ``shown``); "shape": by those of the window.
RULES = {
    "picture": "picture",
    "video": "picture",
    "features": "shape",                                         # a picture and a table, divided as the person likes
    "3d": "shape",                                               # it can be turned: no proportions of its own
    "chart": "shape",                                            # these fill the room that they get
    "graph": "shape",
    "plot": "shape",
    "waveform": "shape",
    "timing": "shape",
    "diagram": "shape",
    "lens": "shape",                                             # the drawing and its tables
    "formula": "shape",                                          # lines and the table of their symbols
    "text": "shape",
    "table": "shape",
    "number": "shape",
}


def side_for_picture(room, shown, row, column, now="top"):
    """"top" or "left": where the picture is seen larger.

    room: (width, height) for the picture and the buttons together; shown: (width, height, beside, below) = the size of the picture and the
    pixels beside and below it that the pane needs itself; row, column: height of the row, width of the column. A gain below ``GAIN``
    pixels changes nothing, so that the buttons do not jump while the window is being resized."""
    width, height, beside, below = shown
    if min(width, height) <= 0:
        return now
    wide, tall = room[0] - beside, room[1] - below
    top, left = min(wide / width, (tall - row) / height), min((wide - column) / width, tall / height)
    if max(top, left) <= 0:
        return now
    gain = (left - max(top, 0)) * max(width, height)
    return "left" if gain >= GAIN else "top" if gain <= -GAIN else now


def side(mode, kind, room, shown, row, column, now="top"):
    """Where the buttons stand in a window of this *kind*. A *mode* other than "auto" is the choice of the person."""
    if mode in SIDES[1:]:
        return mode
    now = "left" if now in ("left", "right") else "top"
    if min(room) <= 0:
        return now
    if RULES.get(kind, "shape") == "picture":
        return side_for_picture(room, shown, row, column, now) if shown else now
    from studio_panels import strip_side
    return strip_side(room[0], room[1], now)


# --------------------------------------------------------------------------- #
# the file with what the person has chosen for the windows
# --------------------------------------------------------------------------- #
def path_of_choices():
    """The file: ``FULLSEYE_WINDOWS``, else in the folder for data of this user. ``None`` without a screen: nothing is kept there."""
    if os.environ.get("FULLSEYE_WINDOWS"):
        return os.environ["FULLSEYE_WINDOWS"]
    if os.environ.get("QT_QPA_PLATFORM", "").startswith(("offscreen", "minimal")):
        return None
    if os.name == "nt":
        folder = os.environ.get("LOCALAPPDATA")
        return os.path.join(folder, "Fullseye", "windows.json") if folder else None
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "fullseye", "windows.json")


def read_part(name):
    """One part of the file. A missing or broken file is an empty one."""
    try:
        with open(path_of_choices() or "", encoding="utf-8") as file:
            part = json.load(file)[name]
    except (OSError, ValueError, KeyError, TypeError):
        return {}
    return part if isinstance(part, dict) else {}


def write_part(name, part):
    """Write one part of the file, completely or not at all; the others stay. False when that is not possible: a window never fails for it."""
    path = path_of_choices()
    if path is None:
        return False
    try:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        whole = {}
        if os.path.exists(path):
            with open(path, encoding="utf-8") as file:
                whole = json.load(file)
        whole = whole if isinstance(whole, dict) else {}
        whole[name] = part
        new = "%s.%d" % (path, os.getpid())
        with open(new, "w", encoding="utf-8") as file:
            json.dump(whole, file, ensure_ascii=False, indent=1)
        os.replace(new, path)
    except (OSError, ValueError):
        return False
    return True


def chosen():
    """``{"buttons": {"side": one of SIDES, "show": one of SHOWS}, "list": the same for the small pictures,
    "cube": for the cube of a 3-D window}``: one choice for all windows."""
    found = {}
    for part, words in (("buttons", {"side": SIDES, "show": SHOWS}), ("list", {"side": LIST_SIDES, "show": LIST_SHOWS}),
                        ("cube", {"side": CORNERS, "show": SHOWS})):
        kept = read_part(part)
        found[part] = {key: kept.get(key) if kept.get(key) in known else known[0] for key, known in words.items()}
    return found
