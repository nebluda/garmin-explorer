#!/usr/bin/env python3
"""Rebuild site/data.json from the database, without contacting Garmin."""

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from lib.export import export_site_data

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    export_site_data()
