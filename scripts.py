"""Start the backend with the project's Python 3.13 environment.

    python scripts.py            starts the server
    python scripts.py migrate    runs any other manage.py command

Works from any folder and with any active environment.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PYTHON = ROOT / ".venv313" / "Scripts" / "python.exe"


def main():
    if not PYTHON.exists():
        sys.exit("Python environment not found: {}".format(PYTHON))
    command = [str(PYTHON), "manage.py"] + (sys.argv[1:] or ["runserver"])
    try:
        return subprocess.call(command, cwd=str(ROOT / "backend"))
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
