"""Start UtilityForge's local FastAPI web application."""

from __future__ import annotations

import sys
from pathlib import Path


def main() -> None:
    try:
        import uvicorn
    except ImportError as error:
        raise SystemExit("FastAPI is not installed yet. Run: python -m pip install -r requirements.txt") from error

    project_folder = Path(__file__).resolve().parent
    sys.path.insert(0, str(project_folder))
    print("\nUtilityForge is starting.")
    print("Open http://127.0.0.1:8000 in your browser.")
    print("Keep this Terminal window open while you use the application.\n")
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=False, log_level="info")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nUtilityForge has stopped.")
    except Exception as error:
        print(f"UtilityForge could not start: {error}")
        print("Check the installation steps in README.md, then try again.")
        raise SystemExit(1) from error
