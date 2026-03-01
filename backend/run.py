"""
Flash Navigator — Local Dev Entry Point
========================================
Use this instead of calling uvicorn directly on Windows.
Sets WindowsProactorEventLoopPolicy BEFORE uvicorn creates its event loop,
which is required for Playwright's create_subprocess_exec to work on Windows
with Python 3.12+.

NOTE: reload=False is intentional. With reload=True, uvicorn spawns a child
process that starts BEFORE this policy is applied, so Playwright would break.
Restart run.py manually after code changes.

Usage:
    python run.py
"""

import sys
import asyncio

# Must be set before uvicorn creates the event loop.
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=7999,
        # reload=False is required on Windows: reload spawns a subprocess which
        # loses the ProactorEventLoop policy, breaking Playwright subprocess transport.
        reload=False,
        loop="asyncio",
    )
