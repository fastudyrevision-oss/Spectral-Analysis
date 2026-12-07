# -*- coding: utf-8 -*-
"""
GUI Launcher - Start the SALIBS Desktop Application

Run this script to launch the PyQt6 desktop application.
"""

import sys
import os
import traceback
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent))

# Ensure Windows associates the process with our AppUserModelID for taskbar grouping & icon
if sys.platform == "win32":
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "jfdtech.salibs.1.2.0"
        )
    except Exception:
        pass


def _show_fatal_error(error_msg: str) -> None:
    """Display a fatal error message to the user before application exits."""
    # Write to crash log in %APPDATA%/SALIBS or local directory
    try:
        appdata = os.environ.get("APPDATA", "")
        if appdata:
            crash_dir = Path(appdata) / "SALIBS"
            crash_dir.mkdir(parents=True, exist_ok=True)
            log_file = crash_dir / "crash.log"
        else:
            log_file = Path("crash.log")
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(f"\n--- FATAL ERROR ---\n{error_msg}\n")
    except Exception:
        pass

    # Attempt native Windows MessageBox if GUI is not running
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(
                0,
                f"SALIBS failed to start:\n\n{error_msg[:1000]}\n\nSee crash.log for details.",
                "SALIBS Startup Error",
                0x10 | 0x0  # MB_ICONERROR | MB_OK
            )
            return
        except Exception:
            pass

    print(f"FATAL ERROR:\n{error_msg}", file=sys.stderr)


def _selftest(out_path: str) -> int:
    """Headless packaging check: exercise pandas CSV/Excel I/O, write result to out_path."""
    import io
    try:
        import pandas as pd
        pd.read_csv(io.StringIO("wavelength,intensity\n1.0,2.0\n3.0,4.0\n"))
        buf = io.BytesIO()
        pd.DataFrame({"a": [1]}).to_excel(buf, index=False)
        pd.read_excel(io.BytesIO(buf.getvalue()))
        msg, code = "SELFTEST OK", 0
    except Exception:
        msg, code = "SELFTEST FAIL\n" + traceback.format_exc(), 1
    Path(out_path).write_text(msg, encoding="utf-8")
    return code


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(_selftest(sys.argv[sys.argv.index("--selftest") + 1]))
    try:
        from src.gui.main_window import main
        main()
    except Exception:
        _show_fatal_error(traceback.format_exc())
        sys.exit(1)

