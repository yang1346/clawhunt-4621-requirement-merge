"""``merge`` reads ``--in``; skip dispatched commands cleanly."""

from __future__ import annotations

import sys
from pathlib import Path

if __package__ in (None, ""):  # allow `python pcb_requirement_merge/cli.py`
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from pcb_requirement_merge.cli import main
else:
    from .cli import main

raise SystemExit(main())
