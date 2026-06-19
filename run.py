#!/usr/bin/env python3
"""
Discord Bot Entry Point
Run with: python run.py
"""

import sys
import os
import asyncio
from pathlib import Path

# Add the workspace root to Python path
workspace_root = Path(__file__).parent
sys.path.insert(0, str(workspace_root))

if __name__ == '__main__':
    from bot.main import main, TOKEN

    if not TOKEN:
        print("ERROR: DISCORD_TOKEN not set in .env file")
        sys.exit(1)

    print("Starting Discord Bot...")
    asyncio.run(main())
