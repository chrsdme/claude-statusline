import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "statusline.py")
INSTALL = os.path.join(HERE, "install.py")
ANSI = re.compile(r"\033\[[0-9;]*m")


def run(data, raw=None, cwd=None):
    payload = raw if raw is not None else json.dumps(data)
    p = subprocess.run([sys.executable, SCRIPT], input=payload.encode(), stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, cwd=cwd)
    assert p.returncode == 0, p.stderr
    return p.stdout.decode("utf-8")


def jl(path):
    with open(path) as fh:
        return json.load(fh)


def plain(s):
    return ANSI.sub("", s)


def full(now=None, cwd="/nonexistent-dir"):
    now = now or time.time()
    return {
        "version": "2.1.325",
        "model": {"display_name": "Sonnet 5.5"},
        "workspace": {"current_dir": cwd},
        "effort": {"level": "medium"},
        "context_window": {"context_window_size": 1000000, "used_percentage": 5,
                           "current_usage": {"input_tokens": 1088, "cache_creation_input_tokens": 5000,
                                             "cache_read_input_tokens": 45000}},
        "rate_limits": {"five_hour": {"used_percentage": 2.0}, "seven_day": {"used_percentage": 1.0}},
        "prompt_cache": {"warm": True, "caching_observed": True, "ttl": "1h", "expires_at": now + 3515,
                         "hit_ratio": 0.94, "recache_tokens_if_cold": 45000},
    }


class Render(unittest.TestCase):
    def test_full_example_matches_the_requested_layout(self):
        out = plain(run(full()))
        row1, row2 = out.strip("\n").split("\n")
        self.assertIn("\U0001F916 Sonnet 5.5", row1)
        self.assertIn("effort:medium", row1)
        self.assertIn("\U0001F9E0 ctx (51088/1000000) ░░░░░░░░░░ \U0001F4CA 5% used", row1)
        self.assertIn("⌛ 5h ▓▓▓▓▓▓▓▓▓░ 98% left", row1)
        self.assertIn("7d ▓▓▓▓▓▓▓▓▓░ 99% left", row1)
        self.assertTrue(row1.startswith("| ") and row1.endswith(" |"))
        self.assertIn("\U0001F4DF v2.1.325", row2)
        self.assertIn("@", row2)
        self.assertIn("\U0001F4C1 /nonexistent-dir", row2)
        self.assertRegex(row2, r"Cache Timer: 58:\d\d \(1h\)")
        self.assertIn("Cache hit: 94%", row2)

    def test_colours(self):
        out = run(full())
        self.assertIn("\033[38;5;208m", out)   # orange ctx bar
        self.assertIn("\033[38;5;40m", out)    # green 5h bar
        self.assertIn("\033[38;5;39m", out)    # blue 7d bar

    def test_alert_turns_bars_red(self):
        d = full()
        d["context_window"]["used_percentage"] = 93
        d["rate_limits"]["five_hour"]["used_percentage"] = 95
        out = run(d)
        self.assertNotIn("\033[38;5;208m", out)
        self.assertNotIn("\033[38;5;40m▓", out)
        self.assertIn("\033[38;5;196m", out)

    def test_no_rate_limits_and_no_effort(self):
        d = full()
        del d["rate_limits"], d["effort"]
        row1 = plain(run(d)).split("\n")[0]
        self.assertNotIn("5h", row1)
        self.assertNotIn("7d", row1)
        self.assertNotIn("effort", row1)
        self.assertIn("ctx", row1)

    def test_no_prompt_cache_old_claude_code(self):
        d = full()
        del d["prompt_cache"]
        row2 = plain(run(d)).split("\n")[1]
        self.assertNotIn("Cache", row2)

    def test_cache_cold_and_off(self):
        d = full()
        d["prompt_cache"].update({"warm": False, "expires_at": None})
        self.assertIn("Cache Timer: cold (~45k to re-cache)", plain(run(d)))
        d["prompt_cache"] = {"caching_observed": False}
        self.assertIn("Cache Timer: off", plain(run(d)))

    def test_cache_timer_over_one_hour_and_short(self):
        d = full()
        d["prompt_cache"]["expires_at"] = time.time() + 3605
        self.assertRegex(plain(run(d)), r"Cache Timer: 1:00:0\d")
        d["prompt_cache"]["expires_at"] = time.time() + 42
        self.assertRegex(plain(run(d)), r"Cache Timer: 00:4\d")

    def test_hit_ratio_null(self):
        d = full()
        d["prompt_cache"]["hit_ratio"] = None
        self.assertIn("Cache hit: --", plain(run(d)))

    def test_null_context_usage_early_in_session(self):
        d = full()
        d["context_window"] = {"context_window_size": 200000, "used_percentage": None, "current_usage": None}
        out = plain(run(d))
        self.assertIn("ctx (0/200000)", out)
        self.assertIn("0% used", out)

    def test_garbage_and_empty_input_never_crash(self):
        self.assertIn("could not read", run(None, raw="not json"))
        self.assertIn("statusline", run(None, raw="[1,2,3]") + "statusline")
        self.assertNotIn("Traceback", run(None, raw=""))
        self.assertNotIn("Traceback", run({"model": 5, "context_window": "x", "rate_limits": []}))

    def test_git_branch_and_detached_head(self):
        with tempfile.TemporaryDirectory() as t:
            g = ["git", "-C", t, "-c", "user.name=t", "-c", "user.email=t@t"]
            subprocess.run(["git", "init", "-q", t], check=True)
            subprocess.run(g + ["checkout", "-q", "-b", "feature/statusline"], check=True)
            subprocess.run(g + ["commit", "-q", "--allow-empty", "-m", "x"], check=True)
            self.assertIn("Git Branch: feature/statusline", plain(run(full(cwd=t))))
            subprocess.run(g + ["checkout", "-q", "--detach"], check=True)
            self.assertRegex(plain(run(full(cwd=t))), r"Git Branch: \([0-9a-f]{7,}\)")
        self.assertNotIn("Git Branch", plain(run(full(cwd="/nonexistent-dir"))))

    def test_it_is_fast(self):
        t0 = time.time()
        for _ in range(5):
            run(full())
        self.assertLess((time.time() - t0) / 5, 0.5)


class Installer(unittest.TestCase):
    def inst(self, d, *args):
        return subprocess.run([sys.executable, INSTALL, "--config-dir", d] + list(args), stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    def test_install_merge_idempotent_uninstall(self):
        with tempfile.TemporaryDirectory() as d:
            sp = os.path.join(d, "settings.json")
            with open(sp, "w") as fh:
                json.dump({"theme": "dark", "permissions": {"allow": ["Bash(ls)"]}}, fh)
            os.chmod(sp, 0o640)
            self.assertEqual(self.inst(d, "--dry-run").returncode, 0)
            self.assertNotIn("statusLine", jl(sp))
            self.assertEqual(self.inst(d).returncode, 0)
            s = jl(sp)
            self.assertEqual(s["theme"], "dark")
            self.assertEqual(s["permissions"], {"allow": ["Bash(ls)"]})
            self.assertEqual(s["statusLine"]["type"], "command")
            self.assertEqual(s["statusLine"]["refreshInterval"], 1)
            self.assertIn("statusline.py", s["statusLine"]["command"])
            self.assertTrue(os.path.exists(os.path.join(d, "statusline.py")))
            self.assertEqual(os.stat(sp).st_mode & 0o777, 0o640)
            self.assertTrue([f for f in os.listdir(d) if f.startswith("settings.json.bak-")])
            self.assertEqual(self.inst(d).returncode, 0)   # second run is fine
            self.assertEqual(self.inst(d, "--uninstall").returncode, 0)
            s = jl(sp)
            self.assertNotIn("statusLine", s)
            self.assertEqual(s["theme"], "dark")

    def test_foreign_status_line_is_not_replaced_without_force(self):
        with tempfile.TemporaryDirectory() as d:
            sp = os.path.join(d, "settings.json")
            foreign = {"type": "command", "command": "~/other.sh"}
            with open(sp, "w") as fh:
                json.dump({"statusLine": foreign}, fh)
            self.assertEqual(self.inst(d).returncode, 2)
            self.assertEqual(jl(sp)["statusLine"], foreign)
            self.assertEqual(self.inst(d, "--force").returncode, 0)
            self.assertIn("statusline.py", jl(sp)["statusLine"]["command"])

    def test_broken_settings_json_is_left_alone(self):
        with tempfile.TemporaryDirectory() as d:
            sp = os.path.join(d, "settings.json")
            with open(sp, "w") as fh:
                fh.write("{ not json")
            self.assertEqual(self.inst(d).returncode, 1)
            with open(sp) as fh:
                self.assertEqual(fh.read(), "{ not json")
            self.assertFalse(os.path.exists(os.path.join(d, "statusline.py")))

    def test_fresh_config_dir_and_events_only_mode(self):
        with tempfile.TemporaryDirectory() as t:
            d = os.path.join(t, "new")
            self.assertEqual(self.inst(d, "--refresh", "0").returncode, 0)
            s = jl(os.path.join(d, "settings.json"))
            self.assertNotIn("refreshInterval", s["statusLine"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
