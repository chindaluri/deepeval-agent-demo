"""Red-team the guarded ShopEasy support agent.

    python -m evals run red-team
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from evals.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main(["run", "red-team"]))
