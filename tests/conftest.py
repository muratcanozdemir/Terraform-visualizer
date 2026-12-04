import sys
from pathlib import Path

# The page loads these modules side by side in Pyodide, so import them the same way
ROOT = Path(__file__).parent.parent
sys.path[:0] = [str(ROOT / "src/tfviz/site"), str(ROOT / "scripts")]
