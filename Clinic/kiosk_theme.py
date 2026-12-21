# -*- coding: utf-8 -*-
"""
Patient kiosk theme.

The kiosk uses the application-wide theme in ../app_theme.py so the patient
screens, the medication screens and all dialogs share one font, one type
scale and one set of styles. This module only makes that file importable
when the kiosk is started on its own (python3 kiosk_main.py).
"""

import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.append(_ROOT)

from app_theme import *  # noqa: F401,F403
from app_theme import (  # noqa: F401  (explicit names used by the kiosk)
    apply_app_theme, apply_theme, clear_status, make_button, make_card,
    make_header, make_label, make_page, make_status_label, px, set_status,
    ProfileView, ScannerFocusGuard, clean_display,
)
