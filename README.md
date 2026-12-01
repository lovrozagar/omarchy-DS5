# ds5

DualSense drives the Omarchy / Hyprland desktop: cursor, scroll, shortcuts, an on-screen keyboard and a cheat sheet.

- Run: `ds5 start|stop|restart|status|log`, toggles: `ds5 osk|help|game|auto`
- Install on a fresh machine: `./install.sh`
- Tests: `/usr/bin/python3 -m unittest discover -s tests -t .`

Start reading at `dualsense/app.py`. Tuning lives in `dualsense/config.py`, button mappings in `dualsense/bindings.py`,
keyboard keys in `dualsense/keyboard/layout.py`, cheat-sheet text in `dualsense/cheatsheet/content.py`.
