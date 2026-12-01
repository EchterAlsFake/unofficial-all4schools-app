from pathlib import Path
import sys

# Mobile build tools stage the source tree alongside this entry point.
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from all4schools.app import main

if __name__ == "__main__":
    raise SystemExit(main())
