#!/usr/bin/python3
"""Entry point of `ds5 run`: see dualsense/xbox/run.py. A script, so the game gets neither a PYTHONPATH nor another folder."""
import sys

from dualsense.xbox.run import main

main(sys.argv[1:])
