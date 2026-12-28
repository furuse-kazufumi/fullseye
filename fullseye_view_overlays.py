# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""What a window lays over its content (a mark, the numbers of regions, a legend, a scale bar ...), and which of it is hidden.

Hiding changes only what is painted: never the picture, a number that is computed, or what ``window:NAME`` hands on. There is no Qt in here; the panes
take :class:`Overlays` as a second base class and ask ``name in self.hidden`` where they paint.
"""
import re

#: name -> what the menu says; in the order of the menu.
NAMES = {
    "mark": "Mark (cross, rectangle)",
    "insets": "Small windows",
    "selection": "What is selected",
    "regions": "Colours and outlines of the regions",
    "numbers": "Numbers of the regions",
    "grid": "Borders and values of the pixels",
    "names": "Names",
    "dimensions": "Dimensions",
    "axes": "Axes",
    "limits": "Lines of the limits",
    "time": "Lines of the time",
    "captions": "Captions",
    "colours": "Colour bar",
    "legend": "Legend",
    "scale": "Scale bar",
    "map": "Overview",
}
ALL = frozenset(NAMES)
#: A picture without one of these says less than it seems to: copying and saving tell it, and go on.
MISSED = ("insets", "colours", "legend", "scale")
_OTHER = {"cross": "mark", "inset": "insets", "callouts": "insets", "marks": "mark", "rectangle": "mark", "selected": "selection", "region": "regions", "outlines": "regions", "outline": "regions",
          "number": "numbers", "ids": "numbers", "pixels": "grid", "values": "grid", "name": "names", "dimension": "dimensions", "axis": "axes",
          "limit": "limits", "cursor": "time", "caption": "captions", "colors": "colours", "colorbar": "colours", "colourbar": "colours",
          "colour-bar": "colours", "color-bar": "colours", "legends": "legend", "scalebar": "scale", "scale-bar": "scale", "overview": "map"}
WORDS = ('"none" (hide all), "all", "back" (as before "none"), "tidy" (for a screenshot: the buttons, the small pictures and the cube hide, too), '
         'or names: "legend scale" (only these), "legend off, scale on" or "-legend +scale" (the others stay). Names: ' + ", ".join(NAMES))


def read(words, hidden=frozenset()):
    """What the text means for a window in which *hidden* is hidden: the new set of hidden names, or "back" or "tidy"."""
    if not isinstance(words, str):
        words = " ".join(map(str, words if isinstance(words, (list, tuple, set, frozenset)) else [words]))
    parts = [w for w in re.split(r"[\s,;]+", re.sub(r"\b(colou?r|scale)[ _]bar\b", r"\1-bar", words.strip().lower())) if w]
    if not parts:
        raise ValueError("which overlays? " + WORDS)
    if len(parts) == 1:
        word = {"off": "none", "hide": "none", "nothing": "none", "on": "all", "show": "all", "everything": "all", "restore": "back",
                "screenshot": "tidy", "clean": "tidy"}.get(parts[0], parts[0])
        if word in ("back", "tidy"):
            return word
        if word in ("none", "all"):
            return ALL if word == "none" else frozenset()
    only, change, last = [], {}, None
    for part in parts:
        if part in ("on", "off") and last:                       # "legend off": the name before it was not meant alone
            only.remove(last)
            change[last], last = part == "on", None
            continue
        sign, name = (part[0], part[1:]) if part[0] in "+-" else ("", part)
        name = _OTHER.get(name, name)
        if name not in NAMES:
            raise ValueError("%r is no overlay; use %s" % (part, WORDS))
        if sign:
            change[name], last = sign == "+", None
        else:
            only.append(name)
            last = name
    now = ALL - set(only) if only else set(hidden)
    return frozenset(now - {n for n, on in change.items() if on} | {n for n, on in change.items() if not on})


class Overlays:
    """The part of a pane that knows its overlays. A pane overrides :meth:`present` and, when it keeps a drawing, :meth:`overlays_changed`."""

    _hidden = frozenset()

    @property
    def hidden(self):
        """The names that are not painted, also those of which there is nothing at the moment."""
        return self._hidden

    @hidden.setter
    def hidden(self, names):
        names = frozenset(names)
        if names != self._hidden:
            self._hidden = names
            self.overlays_changed()

    def present(self):
        """The names of what there is now, painted or hidden."""
        return ()

    def overlays_changed(self):
        self.update()

    def overlays(self):
        """``{name: is it painted}`` in the order of the menu, only for what there is now."""
        there, hidden = set(self.present()), self.hidden
        return {name: name not in hidden for name in NAMES if name in there}

    tidy = False                                                 # the window is made ready for a screenshot: no hints for the mouse either

    def set_tidy(self, on):
        """Buttons that a pane has itself, in ``bar``, go away for a screenshot, too."""
        self.tidy = on
        if getattr(self, "bar", None) is not None:
            self.bar.setVisible(not on)
        self.overlays_changed()

    def missed(self):
        """English, for the answer to a call: ``"; without legend"``."""
        left = [NAMES[name].lower() for name, seen in self.overlays().items() if not seen and name in MISSED]
        return "; without the " + ", ".join(left) + " (hidden in the window)" if left else ""

    def without(self, note):
        """*note* ("copied"), and in the same line what a reader of the picture will miss."""
        from fullseye_view_widget import tr
        left = [tr(NAMES[name]) for name, seen in self.overlays().items() if not seen and name in MISSED]
        return " ".join(filter(None, (note, "(%s)" % tr("without: %s") % ", ".join(left)))) if left else note

    def saved(self, note, path):
        """:meth:`without` for a file: only a drawing can miss something, a table cannot."""
        return self.without(note) if str(path).lower().endswith((".png", ".svg", ".pdf", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp", ".drawing.json")) else note
