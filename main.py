#!/usr/bin/env python3
"""Start MiKan. Projects are stored in ``.proj/`` beside this file."""

from pathlib import Path

from mikan.ui import run

if __name__ == "__main__":
    run(Path(__file__).resolve().parent / ".proj")
