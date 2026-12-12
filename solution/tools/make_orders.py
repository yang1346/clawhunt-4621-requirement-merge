"""Regenerate the 20-order mock corpus (``fixtures/orders/*.json``).

This is the entry point the delivery promised as ``tools/make_orders.py``.  The
generator itself lives in :mod:`pcb_requirement_merge.tools.make_orders` so the
package and the tests can import it; this launcher only fixes up ``sys.path`` and
forwards the command line, which keeps both of these working:

    python tools/make_orders.py --out fixtures/orders
    python -m pcb_requirement_merge.tools.make_orders --out fixtures/orders

Everything is seeded (``order_no`` -> ``random.Random(4621 * 1000 + order_no)``), so
regenerating produces the exact same bytes on any machine.
"""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from pcb_requirement_merge.tools.make_orders import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
