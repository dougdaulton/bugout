"""Sane's operator CLI with Bugout's settings names: ``python -m app.cli ...``.

The same commands as ``python -m sane_core.cli`` (``db upgrade``, ``demo
seed``, ``admin grant``, ...). Going through Bugout's package first fills
Sane's settings from Bugout's names (``app/sane_env.py``), so the deploy step
reads the same ``.env`` as the API.
"""

from __future__ import annotations

import sys

from sane_core.cli.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
