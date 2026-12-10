"""Allow running `python3 -m pyxray` directly."""

from pyxray.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
