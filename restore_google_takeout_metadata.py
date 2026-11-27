# -*- coding: utf-8 -*-
"""Restore Google Takeout Metadata: launcher.

Run with:  python restore_google_takeout_metadata.py
       or:  python -m takeout_restore

The code lives in the ``takeout_restore`` package.
"""

from takeout_restore.gui.app import main

if __name__ == "__main__":
    main()
