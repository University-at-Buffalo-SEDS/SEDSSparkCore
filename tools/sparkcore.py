#!/usr/bin/env python3
"""SparkCore host tool; see host/sparkcore/cli.py and docs/host-tools.md."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "host"))

from sparkcore.cli import main  # noqa: E402

sys.exit(main())
