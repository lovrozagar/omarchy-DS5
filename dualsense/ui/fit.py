"""Shrinks a fixed-size overlay to fit a small screen: the same stylesheet, every size multiplied, scoped to one window.

Sizes are logical pixels, so the monitor's own scale (TV at 2, desk monitor at 1) already does the big part. This only
steps in when the overlay would not fit at all: a 1080p screen, a TV at scale 2, a laptop, a portrait monitor."""
import re

from gi.repository import Gdk, Gtk

from .style import CSS, STYLE_PRIORITY

MIN_FACTOR = 0.5                # below this the text is too small to be worth reading
PROBE_FACTOR = 0.6              # second measuring point: sizes are close to linear in the factor, not proportional
_KEYFRAMES = re.compile(r"@keyframes[^{]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}")
_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")
_SIZE = re.compile(r"(\d+(?:\.\d+)?)(px|pt)")


def fit_factor(full, probe, available):
    """The largest factor whose size fits available, from the (width, height) measured at 1 and at PROBE_FACTOR.

    Fixed spacings, hairlines and rounded font sizes do not shrink, so size = full - slope * (1 - factor)."""
    factor = 1.0
    for full_size, probe_size, room in zip(full, probe, available, strict=True):
        if full_size > room:
            slope = (full_size - probe_size) / (1 - PROBE_FACTOR)
            factor = min(factor, 1 - (full_size - room) / slope if slope > 0 else MIN_FACTOR)
    return max(MIN_FACTOR, factor)


def scaled_css(factor, scope, css=CSS):
    """Every rule again, under .scope, with its px / pt sizes times factor. Hairlines (1px) stay sharp."""
    def scale(match):
        value = float(match.group(1))
        return match.group(0) if value <= 1 else f"{value * factor:.2f}{match.group(2)}"

    rules = []
    for selectors, body in _RULE.findall(_KEYFRAMES.sub("", _COMMENT.sub("", css))):
        scoped = ", ".join(f".{scope} {selector.strip()}" for selector in selectors.split(","))
        rules.append(f"{scoped} {{{_SIZE.sub(scale, body)}}}")
    return "\n".join(rules)


class FitToScreen:
    """Keeps one overlay inside its monitor: a smaller copy of the stylesheet, scoped to the window's css class
    `scope`, when build()'s natural size does not fit. GTK main thread only."""

    def __init__(self, scope, build):
        self.scope, self._build = scope, build
        self.factor = 1.0
        self._provider = None
        self._sizes = None              # natural (width, height) at 1 and at PROBE_FACTOR, measured once
        self._factors = {}              # available (width, height) -> factor that fits

    def fit(self, available):
        """Call before building the window's content: fresh widgets pick up the styles right away."""
        if available not in self._factors:
            self._factors[available] = self._find(available)
        self._apply(self._factors[available])

    def _find(self, available):
        if not self._sizes:
            self._sizes = [self._measure(factor) for factor in (1.0, PROBE_FACTOR)]
        factor = fit_factor(*self._sizes, available)
        while factor > MIN_FACTOR:     # font sizes round, so check the estimate and step down until it fits
            width, height = self._measure(factor)
            if width <= available[0] and height <= available[1]:
                break
            factor = max(MIN_FACTOR, factor - 0.02)
        return factor

    def _measure(self, factor):
        """Natural size of a fresh build() at factor, in an unshown window (already styled widgets would only
        restyle on the next frame)."""
        self._apply(factor)
        probe = Gtk.Window()
        probe.add_css_class(self.scope)
        widget = self._build()
        probe.set_child(widget)
        width = widget.measure(Gtk.Orientation.HORIZONTAL, -1)[1]
        size = width, widget.measure(Gtk.Orientation.VERTICAL, width)[1]
        probe.destroy()
        return size

    def _apply(self, factor):
        if factor == self.factor:
            return
        display = Gdk.Display.get_default()
        if self._provider:
            Gtk.StyleContext.remove_provider_for_display(display, self._provider)
            self._provider = None
        self.factor = factor
        if factor < 1:
            self._provider = Gtk.CssProvider()
            self._provider.load_from_data(scaled_css(factor, self.scope).encode())
            Gtk.StyleContext.add_provider_for_display(display, self._provider, STYLE_PRIORITY + 2)
