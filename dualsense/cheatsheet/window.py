from gi.repository import Gtk
from gi.repository import Gtk4LayerShell as LayerShell

from ..ui.fit import FitToScreen
from ..ui.widgets import (CORNER_GAP, available_size, controls, move_to_focused_monitor, overlay_window, set_class,
                          styled, text)
from .content import LEFT_COLUMN, RIGHT_COLUMN, current_layer

MODE_CLASSES = ("kb", "game")


class CheatSheet:
    """Top-right card on the focused monitor. GTK main thread only."""

    def __init__(self, app, modes, keyboard):
        self._app, self._modes, self._keyboard = app, modes, keyboard
        self._window = None
        self._sections = {}
        self._mode_pill = None
        self._l2_held = False
        self._fit = FitToScreen("ds5-sheet", self._card)    # smaller styles when the monitor is too small

    def toggle(self):
        if self._window:
            self._window.destroy()
            self._window = None
        else:
            self._open()

    def set_l2_held(self, held):
        self._l2_held = held
        self.update()

    def update(self):
        if not self._window:
            return
        active, label, mode_class = current_layer(self._modes.game, self._keyboard.visible, self._l2_held)
        for section_id, box in self._sections.items():
            set_class(box, "active", section_id in active)
        for css_class in MODE_CLASSES:
            set_class(self._mode_pill, css_class, css_class == mode_class)
        self._mode_pill.set_label(label)

    def _open(self):
        window = overlay_window(self._app, "DualSense controls", "ds5-help",
                                edges=[LayerShell.Edge.TOP, LayerShell.Edge.RIGHT],
                                margins={LayerShell.Edge.TOP: CORNER_GAP, LayerShell.Edge.RIGHT: CORNER_GAP})
        window.add_css_class(self._fit.scope)
        monitor = move_to_focused_monitor(window)
        if monitor:
            self._fit.fit(available_size(monitor))
        window.set_child(self._card())
        window.present()
        self._window = window
        self.update()

    def _card(self):
        card = styled(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14), "card", "helpcard")
        card.append(self._title_bar())
        card.append(self._columns())
        return card

    def _title_bar(self):
        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
        titles.append(text("DualSense Controls", "title", xalign=0))
        titles.append(text("The highlighted box is what the controller does right now.", "sub", xalign=0))
        self._mode_pill = text("", "mode", valign=Gtk.Align.CENTER)
        close = styled(Gtk.Button(label="✕", valign=Gtk.Align.CENTER, focusable=False), "close")
        close.connect("clicked", lambda _button: self.toggle())
        bar = Gtk.Box(spacing=12)
        for widget in (titles, self._mode_pill, close):
            bar.append(widget)
        return bar

    def _columns(self):
        control_column = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)   # aligns meanings across sections
        self._sections = {}
        columns = Gtk.Box(spacing=14)
        for sections in (LEFT_COLUMN, RIGHT_COLUMN):
            column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            for section in sections:
                box = self._section(section, control_column)
                column.append(box)
                self._sections[section.id] = box
            columns.append(column)
        return columns

    @staticmethod
    def _section(section, control_column):
        heading = Gtk.Box(spacing=8)
        heading.append(text(section.title.upper(), "sec", xalign=0))
        if section.badge:
            heading.append(text(section.badge, "hold"))
        rows = Gtk.Grid(column_spacing=14, row_spacing=6)
        for row, (spec, meaning) in enumerate(section.rows):
            keycaps = controls(spec)
            control_column.add_widget(keycaps)
            rows.attach(keycaps, 0, row, 1, 1)
            rows.attach(text(meaning, "val", xalign=0), 1, row, 1, 1)
        box = styled(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9), "sect")
        box.append(heading)
        box.append(rows)
        return box
