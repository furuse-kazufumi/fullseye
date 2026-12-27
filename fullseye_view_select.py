# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""What is selected in a window, apart from how a place on the screen becomes regions.

:class:`Picking` keeps the selected rows, the order of things that lie on top of each other, the last click and the last rectangle, and
who has selected. A content adds two answers of its own, and only these know its coordinates:

* ``hits(*point)``: the rows at a place, the one that is meant first (in a picture the smallest region first, in 3-D the nearest);
* ``inside(box, rule)``: a mask of the rows in a rectangle; *rule* is one of :data:`RULES`.

It also has ``numbers`` (the name of each row), ``count`` and ``_changed(order)``.
"""
import numpy as np

RULES = ("inside", "touch")                                      # a rectangle takes what lies whole in it, or all that it touches


def marks(rows, count):
    """A mask from row numbers."""
    out = np.zeros(count, bool)
    if len(rows):
        out[np.asarray(rows, np.int64)] = True
    return out


class Picking:
    """The selection of a content with numbered things."""

    def start_picking(self):
        self.selected = np.zeros(self.count, bool)
        self.anchor = -1                                         # the row of the last click or key
        self.picked = None                                       # the last click: {"point", "hits": rows, "place": which of them}
        self.frame = None                                        # the last rectangle: {"box", "rule"}
        self.rule = "inside"
        self.by_person = False                                   # did the person choose what is selected now?

    def selection_moves(self):
        """Does the order of the rows depend on what is selected?"""
        return False

    def find(self, number):
        """The row of a number."""
        unsigned = self.count and self.numbers.dtype.kind == "u" and number >= 0       # else both would be compared as float64
        at = int(np.searchsorted(self.numbers, self.numbers.dtype.type(number) if unsigned else number)) if self.count else 0
        if at >= self.count or self.numbers[at] != number:
            raise ValueError("there is no region %s%s" % (number, "; the numbers go from %d to %d" % (self.numbers[0], self.numbers[-1])
                                                          if self.count else ": the picture has no regions"))
        return at

    def select(self, numbers=(), how="set"):
        """Select by numbers. *how*: set, add, remove or toggle."""
        numbers = [numbers] if isinstance(numbers, (int, np.integer)) else list(numbers)
        self.select_rows([self.find(int(n)) for n in numbers], how)

    def select_rows(self, rows, how="set"):
        """The same for rows (0..n-1); a bool array counts as well."""
        if how not in ("set", "add", "remove", "toggle"):
            raise ValueError("how is set, add, remove or toggle, not %r" % (how,))
        rows = np.asarray(rows)
        chosen = rows if rows.dtype == bool else np.isin(np.arange(self.count), rows) if len(rows) > 50 else marks(rows, self.count)
        self.selected = {"set": chosen, "add": self.selected | chosen, "remove": self.selected & ~chosen, "toggle": self.selected ^ chosen}[how].copy()
        if rows.dtype != bool and len(rows):
            self.anchor = int(rows[-1])
        self.picked = self.frame = None
        self._changed(self.selection_moves())

    def pick(self, *point, how="set", near=0):
        """A click; the row it means, or -1. A further click at the same place (at most *near* away in each direction) means the next
        thing there, after the last one the first again. *how*: set or toggle (Ctrl)."""
        hits, last = self.hits(*point), self.picked
        again = (last is not None and hits and hits == last["hits"] and max(abs(a - b) for a, b in zip(point, last["point"])) <= near
                 and (how == "toggle" or self.selected[hits[last["place"]]]))
        place = (last["place"] + 1) % len(hits) if again else 0
        self.select_rows(hits[place:place + 1], how if hits else "set" if how == "set" else "add")
        self.picked = {"point": last["point"] if again else tuple(int(v) for v in point), "hits": hits, "place": place}
        return hits[place] if hits else -1

    def select_frame(self, box, how="set", rule=None):
        """All things in a rectangle, also those below others. Returns how many it has met."""
        rule = rule or self.rule
        if rule not in RULES:
            raise ValueError("a rectangle takes what is inside or all that it may touch: %s, not %r" % (" or ".join(RULES), rule))
        found = self.inside(box, rule)
        self.select_rows(found, how)
        self.frame = {"box": [int(v) for v in box], "rule": rule}
        return int(found.sum())

    def selection_facts(self, most=20):
        """The selected numbers, who chose them, all things at the last click, and the last rectangle."""
        rows = np.flatnonzero(self.selected)
        out = {"labels": self.numbers[rows[:most]].tolist(), "by": "person" if self.by_person else "program"}
        if len(rows) > most:
            out["labels_total"] = len(rows)
        if self.picked is not None and self.picked["hits"]:
            out["clicked"] = {"point": list(self.picked["point"]), "labels": self.numbers[self.picked["hits"]].tolist()}
        if self.frame is not None:
            out["frame"] = self.frame["box"]
            out["frame_rule"] = self.frame["rule"]
        return out
