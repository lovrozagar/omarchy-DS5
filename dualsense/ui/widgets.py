from gi.repository import Gdk, Gtk
from gi.repository import Gtk4LayerShell as LayerShell

from .. import hyprland

CORNER_GAP = 20          # cheat sheet and toast: same distance from the top and the right edge
FACE_BUTTONS = {"✕": "g-x", "○": "g-ci", "△": "g-tri", "□": "g-sq"}     # PlayStation colours


def styled(widget, *css_classes):
    for css_class in css_classes:
        widget.add_css_class(css_class)
    return widget


def set_class(widget, css_class, on):
    (widget.add_css_class if on else widget.remove_css_class)(css_class)


def text(label, *css_classes, **properties):
    return styled(Gtk.Label(label=label, **properties), *css_classes)


def button_classes(glyph):
    """Face buttons are round and coloured; every other control is a grey keycap."""
    return (FACE_BUTTONS[glyph], "face") if glyph in FACE_BUTTONS else ("g-sh",)


def controls(spec):
    """'L2 + △ / □' -> keycaps for L2, △ and □, with + and / left plain between them."""
    box = Gtk.Box(spacing=4)
    for token in spec.split():
        if token in ("+", "/"):
            box.append(text(token, "plus"))
        else:
            box.append(text(token, "gl", *button_classes(token)))
    return box


def overlay_window(app, title, namespace, edges, margins):
    """A layer-shell window above everything that never takes keyboard focus away from the app."""
    window = Gtk.Window(application=app, title=title)
    LayerShell.init_for_window(window)
    LayerShell.set_namespace(window, namespace)
    LayerShell.set_layer(window, LayerShell.Layer.OVERLAY)
    LayerShell.set_keyboard_mode(window, LayerShell.KeyboardMode.NONE)
    for edge in edges:
        LayerShell.set_anchor(window, edge, True)
    for edge, pixels in margins.items():
        LayerShell.set_margin(window, edge, pixels)
    return window


def move_to_focused_monitor(window):
    """Returns the monitor, or None when it cannot be told (the window then stays where it was)."""
    monitor = _focused_monitor()
    if monitor:
        LayerShell.set_monitor(window, monitor)
    return monitor


def available_size(monitor):
    """Logical (width, height) an overlay in a corner of monitor may take: minus bars and CORNER_GAP all round."""
    geometry = monitor.get_geometry()
    horizontal, vertical = hyprland.reserved_space(monitor.get_connector())
    return geometry.width - horizontal - 2 * CORNER_GAP, geometry.height - vertical - 2 * CORNER_GAP


def _focused_monitor():
    name = hyprland.focused_monitor_name()
    monitors = Gdk.Display.get_default().get_monitors()
    for index in range(monitors.get_n_items()):
        monitor = monitors.get_item(index)
        if monitor.get_connector() == name:
            return monitor
    return None
