from dataclasses import dataclass

from ..config import BOOST


@dataclass
class PadState:
    """What the triggers and sticks are doing, shared by the event reader and the button router."""
    l2: bool = False                # L2 held: functions layer / app-list modifier
    r2: bool = False                # R2 held: cursor and scroll at BOOST speed
    r2_boosted: bool = False        # the left stick moved during this R2 hold, so its release is no Enter
    cross_clicks: bool = True       # desktop ✕: mouse click after the left stick, Enter after the D-pad

    @property
    def speed(self):
        return BOOST if self.r2 else 1.0

    def left_stick_moved(self):
        self.cross_clicks = True
        if self.r2:
            self.r2_boosted = True

    def reset(self):
        self.__init__()
