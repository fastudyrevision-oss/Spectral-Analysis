# -*- coding: utf-8 -*-
"""
PyInstaller Runtime Hook - PyArrow compatibility guard.

Ensures that if pyarrow is excluded from the build, sys.modules does not
contain a partial/poisoned entry that could trigger AttributeError in
libraries checking 'if "pyarrow" in sys.modules'.
"""

import sys

# Ensure any partially-initialized pyarrow reference is removed
if "pyarrow" in sys.modules and sys.modules["pyarrow"] is None:
    del sys.modules["pyarrow"]

# Guard pandas.compat._optional against frozen-mode optional packages (e.g.
# zstandard, pyarrow, etc.) that resolve to a stub without __version__.
try:
    import pandas.compat._optional as _pd_opt
    _orig_import_opt = _pd_opt.import_optional_dependency

    def _safe_import_optional_dependency(name, extra="", errors="raise", min_version=None):
        try:
            return _orig_import_opt(name, extra=extra, errors=errors, min_version=min_version)
        except ImportError:
            if errors in ("ignore", "warn"):
                return None
            raise

    _pd_opt.import_optional_dependency = _safe_import_optional_dependency
except Exception:
    pass

