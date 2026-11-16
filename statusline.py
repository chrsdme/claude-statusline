#!/usr/bin/env python3
"""Claude Code status line, two rows. Python 3.8+, standard library only, no network.

Claude Code runs this on every update and sends one JSON object on stdin.
Field names follow https://code.claude.com/docs/en/statusline

Row 1: model | effort | context bar | 5h limit left | 7d limit left
Row 2: version | user@host: cwd | git branch | cache timer | cache hit ratio

Segments whose data is missing are left out (for example rate limits on an
API-key login, or prompt_cache on Claude Code older than 2.1.251).
"""
import getpass
import json
import os
import socket
import subprocess
import sys
import time

# ---- settings you may want to change -------------------------------------
CFG = {
    "bar_width": 10,
    "alert": True,           # turn a bar red when nearly exhausted (set False to keep fixed colours)
    "alert_used_pct": 90,    # context: red at or above this % used
    "alert_left_pct": 10,    # 5h / 7d: red at or below this % left
    "ctx_color": 208,        # orange   (256-colour palette numbers)
    "five_hour_color": 40,   # green
    "seven_day_color": 39,   # blue
    "red": 196,
    "yellow": 220,
    "green": 40,
    "dim": 245,
}
# ---------------------------------------------------------------------------

RESET = "\033[0m"


def c(text, n):
    return "\033[38;5;%dm%s%s" % (n, text, RESET)


def num(v):
    """Return v as a float, or None when it is missing or not a number."""
    if isinstance(v, bool) or v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def clamp(v, lo=0.0, hi=100.0):
    return max(lo, min(hi, v))


def bar(pct, width):
    """Filled blocks = floor(pct / 100 * width). The bar shows the number printed next to it."""
    filled = int(clamp(pct) / 100.0 * width)
    return "▓" * filled + "░" * (width - filled)


def git_branch(cwd):
    if not cwd or not os.path.isdir(cwd):
        return None
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
    try:
        r = subprocess.run(["git", "-C", cwd, "symbolic-ref", "--quiet", "--short", "HEAD"],
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           timeout=1.5, env=env)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.decode("utf-8", "replace").strip()
        r = subprocess.run(["git", "-C", cwd, "rev-parse", "--short", "HEAD"],
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           timeout=1.5, env=env)
        if r.returncode == 0 and r.stdout.strip():
            return "(%s)" % r.stdout.decode("utf-8", "replace").strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def fmt_clock(seconds):
    seconds = int(max(0, seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return "%d:%02d:%02d" % (h, m, s) if h else "%02d:%02d" % (m, s)


def fmt_tokens(n):
    if n >= 1000000:
        return "%.1fM" % (n / 1e6)
    if n >= 1000:
        return "%dk" % round(n / 1000.0)
    return str(int(n))


def seg_model(d):
    name = (d.get("model") or {}).get("display_name") or (d.get("model") or {}).get("id")
    return "\U0001F916 %s" % name if name else None


def seg_effort(d):
    lvl = (d.get("effort") or {}).get("level")
    return "effort:%s" % lvl if lvl else None


def seg_context(d):
    cw = d.get("context_window") or {}
    size = num(cw.get("context_window_size"))
    usage = cw.get("current_usage") or {}
    used = None
    if usage:
        used = sum(num(usage.get(k)) or 0 for k in
                   ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    pct = num(cw.get("used_percentage"))
    if pct is None and used is not None and size:
        pct = used / size * 100.0
    if pct is None:
        pct = 0.0
    if used is None:
        used = size * pct / 100.0 if size else 0
    pct = clamp(pct)
    color = CFG["ctx_color"]
    if CFG["alert"] and pct >= CFG["alert_used_pct"]:
        color = CFG["red"]
    total = "%d" % size if size else "?"
    return "\U0001F9E0 ctx (%d/%s) %s \U0001F4CA %d%% used" % (
        used, total, c(bar(pct, CFG["bar_width"]), color), round(pct))


def seg_limit(d, key, label, color_key, icon=""):
    win = (d.get("rate_limits") or {}).get(key) or {}
    used = num(win.get("used_percentage"))
    if used is None:
        return None
    left = clamp(100.0 - used)
    color = CFG[color_key]
    if CFG["alert"] and left <= CFG["alert_left_pct"]:
        color = CFG["red"]
    return "%s%s %s %d%% left" % (icon, label, c(bar(left, CFG["bar_width"]), color), round(left))


def seg_host(d):
    try:
        user = getpass.getuser()
    except Exception:
        user = os.environ.get("USER") or os.environ.get("USERNAME") or "?"
    host = socket.gethostname().split(".")[0]
    cwd = (d.get("workspace") or {}).get("current_dir") or d.get("cwd") or os.getcwd()
    return "\U0001F3E0 %s@%s: \U0001F4C1 %s" % (user, host, cwd), cwd


def seg_cache_timer(d, now):
    pc = d.get("prompt_cache")
    if not isinstance(pc, dict):
        return None
    if pc.get("caching_observed") is False:
        return "⏱️ Cache Timer: " + c("off", CFG["dim"])
    exp = num(pc.get("expires_at"))
    if pc.get("warm") and exp is not None and exp > now:
        rem = exp - now
        color = CFG["green"] if rem >= 300 else CFG["yellow"] if rem >= 60 else CFG["red"]
        ttl = pc.get("ttl")
        tail = " " + c("(%s)" % ttl, CFG["dim"]) if ttl else ""
        return "⏱️ Cache Timer: %s%s" % (c(fmt_clock(rem), color), tail)
    cold = num(pc.get("recache_tokens_if_cold"))
    tail = " " + c("(~%s to re-cache)" % fmt_tokens(cold), CFG["dim"]) if cold else ""
    return "⏱️ Cache Timer: %s%s" % (c("cold", CFG["red"]), tail)


def seg_cache_ratio(d):
    pc = d.get("prompt_cache")
    if not isinstance(pc, dict):
        return None
    r = num(pc.get("hit_ratio"))
    if r is None:
        return "\U0001F3AF Cache hit: --"
    pct = clamp(r * 100.0)
    color = CFG["green"] if pct >= 80 else CFG["yellow"] if pct >= 50 else CFG["red"]
    return "\U0001F3AF Cache hit: %s" % c("%d%%" % round(pct), color)


def join_row(segs):
    segs = [s for s in segs if s]
    if not segs:
        return ""
    sep = " " + c("|", CFG["dim"]) + " "
    edge = c("|", CFG["dim"])
    return edge + " " + sep.join(segs) + " " + edge


def render(d, now=None):
    now = time.time() if now is None else now
    host_seg, cwd = seg_host(d)
    branch = git_branch(cwd)
    ver = d.get("version")
    row1 = [
        seg_model(d),
        seg_effort(d),
        seg_context(d),
        seg_limit(d, "five_hour", "5h", "five_hour_color", "⌛ "),
        seg_limit(d, "seven_day", "7d", "seven_day_color"),
    ]
    row2 = [
        "\U0001F4DF v%s" % ver if ver else None,
        host_seg,
        "\U0001F33F Git Branch: %s" % branch if branch else None,
        seg_cache_timer(d, now),
        seg_cache_ratio(d),
    ]
    return join_row(row1) + "\n" + join_row(row2)


def main():
    for stream in (sys.stdout, sys.stdin):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    try:
        raw = sys.stdin.read()
        data = json.loads(raw) if raw.strip() else {}
        if not isinstance(data, dict):
            data = {}
    except (ValueError, OSError):
        print("statusline: could not read the JSON from Claude Code")
        return 0
    try:
        print(render(data))
    except Exception as exc:  # never let a display problem break the session
        print("statusline error: %s" % exc.__class__.__name__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
