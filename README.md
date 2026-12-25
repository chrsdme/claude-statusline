<div align="center">

![Claude Statusline](assets/git-profile/banner.svg)

[![Install](assets/git-profile/nav-1.svg)](#install-any-machine) [![Requirements](assets/git-profile/nav-2.svg)](#what-it-needs) [![Tests](assets/git-profile/nav-3.svg)](#tests)

</div>

# claude-statusline

A two-row status line for Claude Code. One Python file, no dependencies besides Python 3.8+ and git, no network.

```
| 🤖 Sonnet 5.5 | effort:medium | 🧠 ctx (51088/1000000) ░░░░░░░░░░ 📊 5% used | ⌛ 5h ▓▓▓▓▓▓▓▓▓░ 98% left | 7d ▓▓▓▓▓▓▓▓▓░ 99% left |
| 📟 v2.1.325 | 🏠 user@host: 📁 /home/user/project | 🌿 Git Branch: main | ⏱️ Cache Timer: 58:34 (1h) | 🎯 Cache hit: 94% |
```

Colours: context bar orange, 5h bar green, 7d bar blue. A bar turns red when the context is 90% used or a limit has 10% left (set `"alert": False` in `statusline.py` to keep fixed colours).

## Install (any machine)
```
python3 preview.py --plain     # see it with made-up data
python3 install.py --dry-run   # show what would change
python3 install.py             # install
```
`install.py` copies `statusline.py` into `~/.claude/` (or `$CLAUDE_CONFIG_DIR`) and adds one `statusLine` key to `settings.json`. Everything else in that file is kept, and a timestamped backup is made first. If another status line is already configured it asks before replacing it (`--force` skips the question). Remove it again with `python3 install.py --uninstall`.

Several machines:
```
scp -r claude-statusline otherhost:~ && ssh otherhost 'cd claude-statusline && python3 install.py'
```

## What it needs
- Claude Code 2.1.251 or newer for the cache timer and cache hit ratio (the `prompt_cache` object). Older versions simply leave those two segments out.
- The 5h and 7d bars only exist for claude.ai Pro and Max logins; with an API key they are left out. Effort is left out for models without an effort setting.
- `refreshInterval` is set to 1 second so the cache timer ticks. That runs the script once a second per session (a few tens of milliseconds each). Use `python3 install.py --refresh 5` for less, or `--refresh 0` to update only on Claude Code's own events.

## Tests
`python3 -m unittest -v test_statusline` runs the status line against made-up JSON in the documented format (missing fields, bad input, git branch, detached HEAD, cold cache) and tests the installer on temporary config directories. They do not need Claude Code.

## Notes
- Field names come from https://code.claude.com/docs/en/statusline . If a future Claude Code version renames a field, that segment disappears instead of breaking the line.
- Windows: use the same commands with `python` instead of `python3`. The emoji need a terminal font that has them.
