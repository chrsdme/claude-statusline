#!/usr/bin/env python3
"""Install or remove the status line in a Claude Code config directory.

  python3 install.py              install (asks before replacing a different status line)
  python3 install.py --dry-run    show what would change, write nothing
  python3 install.py --uninstall  remove our status line from settings.json
  python3 install.py --force      replace an existing different status line without asking

Options: --config-dir DIR (default: $CLAUDE_CONFIG_DIR or ~/.claude), --refresh N (seconds, default 1),
         --python PATH (interpreter to put in the command, default: the one running this script)

It copies statusline.py into the config directory and merges one key ("statusLine")
into settings.json. Everything else in settings.json is kept. A timestamped backup
of settings.json is made before any change.
"""
import argparse
import json
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT_NAME = "statusline.py"


def load(path):
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as fh:
        text = fh.read()
    if not text.strip():
        return {}
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("settings.json is not a JSON object")
    return data


def write_atomic(path, data, mode=None):
    d = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(prefix=".settings-", dir=d)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        if mode is not None:
            os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def ours(entry, target):
    return isinstance(entry, dict) and target in str(entry.get("command", ""))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config-dir", default=os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude"))
    ap.add_argument("--refresh", type=int, default=1, help="refreshInterval in seconds (minimum 1); 0 = events only")
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--uninstall", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()

    cfg_dir = os.path.abspath(a.config_dir)
    target = os.path.join(cfg_dir, SCRIPT_NAME)
    settings_path = os.path.join(cfg_dir, "settings.json")

    try:
        settings = load(settings_path)
    except (ValueError, OSError) as exc:
        print("ERROR: cannot read %s: %s\nFix or move that file first; nothing was changed." % (settings_path, exc))
        return 1

    current = settings.get("statusLine")

    if a.uninstall:
        if not ours(current, SCRIPT_NAME):
            print("Nothing to remove: the status line in %s is not ours." % settings_path)
            return 0
        print("Would remove statusLine from %s" % settings_path if a.dry_run else "Removing statusLine from %s" % settings_path)
        if not a.dry_run:
            backup = "%s.bak-%s" % (settings_path, time.strftime("%Y%m%d-%H%M%S"))
            shutil.copy2(settings_path, backup)
            del settings["statusLine"]
            write_atomic(settings_path, settings, os.stat(settings_path).st_mode & 0o777)
            print("Backup: %s" % backup)
        return 0

    if a.refresh < 0:
        print("ERROR: --refresh must be 0 or more")
        return 1
    new_entry = {"type": "command", "command": '"%s" "%s"' % (a.python, target), "padding": 0}
    if a.refresh >= 1:
        new_entry["refreshInterval"] = a.refresh

    if current and current != new_entry and not ours(current, SCRIPT_NAME):
        print("A different status line is already configured:\n  %s" % json.dumps(current))
        if not a.force:
            if a.dry_run or not sys.stdin.isatty():
                print("Not replacing it (use --force to replace).")
                return 2
            if input("Replace it? [y/N] ").strip().lower() != "y":
                print("Left unchanged.")
                return 2

    print("Config dir : %s" % cfg_dir)
    print("Script     : %s -> %s" % (os.path.join(HERE, SCRIPT_NAME), target))
    print("statusLine : %s" % json.dumps(new_entry))
    if a.dry_run:
        print("Dry run: nothing written.")
        return 0

    os.makedirs(cfg_dir, exist_ok=True)
    shutil.copy2(os.path.join(HERE, SCRIPT_NAME), target)
    if os.path.exists(settings_path):
        backup = "%s.bak-%s" % (settings_path, time.strftime("%Y%m%d-%H%M%S"))
        shutil.copy2(settings_path, backup)
        mode = os.stat(settings_path).st_mode & 0o777
        print("Backup     : %s" % backup)
    else:
        mode = 0o600
    settings["statusLine"] = new_entry
    write_atomic(settings_path, settings, mode)
    print("Done. Start a new Claude Code session (or send a message) to see it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
