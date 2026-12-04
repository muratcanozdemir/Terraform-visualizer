"""Terraform state dependency visualizer."""

import sys
from pathlib import Path

SITE_DIR = Path(__file__).parent / "site"
# The page's Python modules import each other by plain name, as they do in Pyodide
sys.path.insert(0, str(SITE_DIR))
