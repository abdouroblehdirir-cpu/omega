"""OMEGA data pipeline entry point. Logic lives in omega_data.py, omega_teams.py, omega_core.py and omega_run.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from omega_run import main  # noqa: E402

if __name__ == "__main__":
    main()
