from __future__ import annotations

import sys


def _missing_dependency(exc: ModuleNotFoundError) -> int:
    print(f"Missing dependency: {exc.name}")
    print("Run Install-TouchCam.ps1, then launch TouchCam.cmd.")
    return 2


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        if "--self-test" in argv:
            from .selftest import run

            return run()

        from .gui import main as run_gui
    except ModuleNotFoundError as exc:
        return _missing_dependency(exc)

    run_gui()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
