#!/usr/bin/env python3
"""Show what the status line looks like with made-up data (no Claude Code needed).

  python3 preview.py            coloured, like in the terminal
  python3 preview.py --plain    colours stripped
"""
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
data = {
    "version": "2.1.325",
    "model": {"id": "claude-sonnet-5-5", "display_name": "Sonnet 5.5"},
    "workspace": {"current_dir": os.getcwd()},
    "effort": {"level": "medium"},
    "context_window": {
        "context_window_size": 1000000,
        "used_percentage": 5,
        "current_usage": {"input_tokens": 1088, "cache_creation_input_tokens": 5000, "cache_read_input_tokens": 45000},
    },
    "rate_limits": {
        "five_hour": {"used_percentage": 2.0, "resets_at": int(time.time()) + 3600},
        "seven_day": {"used_percentage": 1.0, "resets_at": int(time.time()) + 86400},
    },
    "prompt_cache": {
        "warm": True, "caching_observed": True, "ttl": "1h",
        "expires_at": int(time.time()) + 3515, "hit_ratio": 0.94, "recache_tokens_if_cold": 45000,
    },
}
out = subprocess.run([sys.executable, os.path.join(HERE, "statusline.py")], input=json.dumps(data).encode(),
                     stdout=subprocess.PIPE).stdout.decode("utf-8")
if "--plain" in sys.argv:
    out = re.sub(r"\033\[[0-9;]*m", "", out)
print(out, end="")
