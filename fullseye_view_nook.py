# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""A small thing over a content, in one of its four corners, that can hide there: used by the cube of the 3-D window.

Hidden, it leaves a sign in its corner and comes back when the mouse stays there.  Nothing of the content moves for it.
"""
import fullseye_view_tools as rows


def spot_in(corner, room, size):
    """``(x, y)`` of a thing of *size* in the *corner* ("top_right" ...) of *room* ``(left, top, right, bottom)``."""
    down, side = corner.split("_")
    left, top, right, bottom = room
    return (left if side == "left" else right - size[0]), (top if down == "top" else bottom - size[1])


def nook_class(QtWidgets, QtGui, QtCore):
    """The part, for one *thing* and its *sign*, both children of *pane*. *busy()*: the thing is in use and must not go."""
    Qt, Type = QtCore.Qt, QtCore.QEvent.Type

    class Nook(QtCore.QObject):
        def __init__(self, pane, thing, sign, busy):
            super().__init__(pane)
            self.pane, self.thing, self.sign, self.busy = pane, thing, sign, busy
            self.corner, self.hides, self.fits, self.near, self.picking = "top_right", False, True, False, False
            self.coming = QtCore.QTimer(self, singleShot=True, interval=rows.WAIT)
            self.coming.timeout.connect(self.arrive)
            self.leaving = QtCore.QTimer(self, singleShot=True, interval=rows.LEAVE)
            self.leaving.timeout.connect(self.leave)
            sign.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            sign.hide()
            pane.installEventFilter(self)
            thing.installEventFilter(self)

        def choose(self, corner, hides):
            """Which corner, and does it hide? What begins to hide is seen for a moment, so that one knows where it went."""
            began, self.corner, self.hides = hides and not self.hides, corner, hides
            self.coming.stop()
            self.thing.setVisible(self.fits and not self.pane.tidy and (not hides or began or not self.thing.isHidden()))
            self.show_sign()
            if hides and not self.thing.isHidden():
                self.leaving.start(rows.PEEK)

        def lay(self, room, fits):
            """The pane has another size: the places in *room* ``(left, top, right, bottom)``. *fits*: is there room for it at all?"""
            for one in (self.thing, self.sign):
                one.move(*map(round, spot_in(self.corner, room, (one.width(), one.height()))))
            if fits != self.fits:
                self.fits = fits
                self.thing.setVisible(fits and not self.hides and not self.pane.tidy)
            self.show_sign()

        def show_sign(self):
            self.sign.setVisible(self.hides and self.fits and self.thing.isHidden() and not self.pane.tidy)

        def arrive(self):
            """The mouse has stayed there. It rests: the system tells the thing only at the next movement that the mouse is over it."""
            self.near = True
            self.come()

        def come(self, stay=0):
            if self.hides and self.fits and not self.pane.tidy:
                self.thing.show()
                self.thing.raise_()
                self.show_sign()
                self.leaving.start(max(rows.LEAVE, stay))

        def leave(self):
            """It goes again, but never while it is in use, the mouse is at it or a menu is open."""
            if not self.hides or self.thing.isHidden():
                return
            if self.busy() or self.near or QtWidgets.QApplication.activePopupWidget() is not None:
                self.leaving.start()
                return
            self.thing.hide()
            self.show_sign()

        def eventFilter(self, thing, event):
            sort = event.type()
            if not self.hides:
                return False
            if sort in (Type.Enter, Type.Leave):
                self.near = thing is self.thing and sort == Type.Enter
                if sort == Type.Leave:
                    self.coming.stop()
            elif thing is self.pane and sort == Type.MouseButtonPress:
                self.coming.stop()
                self.picking = True                              # a click in the content at that place: the next ones too
            elif thing is self.pane and sort == Type.MouseButtonRelease and event.device().type() == QtGui.QInputDevice.DeviceType.TouchScreen:
                if self.thing.geometry().contains(event.position().toPoint()):
                    self.come(rows.TOUCH)
            elif thing is self.pane and sort == Type.MouseMove:
                spot = event.position().toPoint()
                there = self.thing.geometry().contains(spot)
                self.near = there and not self.thing.isHidden()
                self.picking = self.picking and there
                free = event.buttons() == Qt.MouseButton.NoButton and not event.modifiers() & (
                    Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
                if not there or not free or self.picking:
                    self.coming.stop()
                elif self.thing.isHidden() and not self.coming.isActive():
                    self.coming.start()
            return False

    return Nook
