class Highlight:
    """The key the controller points at, moved through rows of uneven keys.

    Up / down keep the column the highlight started in, so the path through wide keys does not drift."""

    def __init__(self, row=2, x=6.25):          # starts on "g"
        self._row, self._x = row, x
        self._keys = []
        self.index = 0

    def attach(self, placed_keys):
        self._keys = placed_keys
        self.index = self._nearest(self._row, self._x)

    def point_at(self, index):
        self.index = index
        self._row, self._x = self._keys[index].row, self._keys[index].centre

    def move(self, rows, columns):
        if columns:
            row = sorted((i for i, k in enumerate(self._keys) if k.row == self._current.row),
                         key=lambda i: self._keys[i].x)
            self.index = row[(row.index(self.index) + columns) % len(row)]
            self._x = self._current.centre
        if rows:
            row_count = max(k.row for k in self._keys) + 1
            self.index = self._nearest((self._current.row + rows) % row_count, self._x)
        self._row = self._current.row

    @property
    def _current(self):
        return self._keys[self.index]

    def _nearest(self, row, x):
        in_row = [i for i, k in enumerate(self._keys) if k.row == row]
        return min(in_row, key=lambda i: abs(self._keys[i].centre - x))
