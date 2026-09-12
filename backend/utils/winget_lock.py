"""winget holds a lock on its own source index; concurrent invocations return
empty output instead of failing loudly. Every winget call in this codebase —
version checks, bulk inventory, upgrades — funnels through this one gate.
"""

import threading

WINGET_LOCK = threading.Lock()
