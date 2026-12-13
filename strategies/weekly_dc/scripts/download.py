#!/usr/bin/env python3
"""Entry point - see strategies/weekly_dc/README.md. Logic lives in strategies/weekly_dc/downloader.py. Run from the repository root."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))   # repository root
from strategies.weekly_dc.downloader import main  # noqa: E402

if __name__ == "__main__":
    main()
