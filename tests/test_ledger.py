"""Checks for the cost history, on synthetic Claude Code transcripts in a temp folder.

    python tests/test_ledger.py        (also runs under pytest)

Never touches ~/.tally or ~/.claude.
"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import tally  # noqa: E402

OPUS = "claude-opus-5-5"


def message(msg_id, ts, inp=1_000_000, out=0, model=OPUS, **usage):
    """One assistant transcript line; 1M input tokens of Opus 5.5 cost $4."""
    return json.dumps({"type": "assistant", "requestId": f"req_{msg_id}", "timestamp": ts,
                       "message": {"id": msg_id, "model": model, "role": "assistant",
                                   "usage": {"input_tokens": inp, "output_tokens": out, **usage}}}) + "\n"


class Sandbox:
    """Points tally at a temp data folder and a temp projects folder."""

    def __init__(self):
        self.root = Path(tempfile.mkdtemp(prefix="tally-test-"))
        self.projects = self.root / "projects"
        self.projects.mkdir()
        data = self.root / "data"
        tally.APP_DIR, tally.PROJECTS_DIR = data, self.projects
        tally.LEDGER_FILE, tally.SCAN_STATE_FILE = data / "ledger.json", data / "scan-state.json"
        tally.BACKUP_DIR, tally.LEGACY_CACHE_FILE = data / "backups", data / "cache.json"

    def write(self, relative, *lines, mode="a"):
        path = self.projects / relative
        long = long_path(path)  # tests also build paths over Windows' 260-char limit
        os.makedirs(os.path.dirname(long), exist_ok=True)
        with open(long, mode, encoding="utf-8") as fh:
            fh.writelines(lines)
        return path

    @staticmethod
    def cycle():
        led = tally.Ledger.load()
        led.scan()
        led.save()
        return led

    def close(self):
        shutil.rmtree(long_path(self.root), ignore_errors=True)


def long_path(path):
    return tally.LONG_PATH_PREFIX + os.path.abspath(path) if os.name == "nt" else str(path)


def total(led):
    return round(led.summary()["all"], 6)


def run(test):
    box = Sandbox()
    try:
        test(box)
    finally:
        box.close()


def should_price_messages_at_list_price_when_scanning(box):
    box.write("p/a.jsonl", message("m1", "2026-11-01T10:00:00.000Z"),
              message("m2", "2026-11-01T11:00:00.000Z", inp=0, out=1_000_000))
    assert total(box.cycle()) == 4.0 + 20.0


def should_count_once_when_a_message_repeats_across_files(box):
    line = message("m1", "2026-11-01T10:00:00.000Z")
    box.write("p/a.jsonl", line)
    box.write("p/subagents/b.jsonl", line)
    box.cycle()
    assert total(box.cycle()) == 4.0


def should_count_only_new_lines_when_a_file_grows(box):
    box.write("p/a.jsonl", message("m1", "2026-11-01T10:00:00.000Z"))
    box.cycle()
    box.write("p/a.jsonl", message("m2", "2026-11-02T10:00:00.000Z"))
    assert total(box.cycle()) == 8.0


def should_keep_history_when_transcripts_are_deleted(box):
    path = box.write("p/a.jsonl", message("m1", "2026-11-01T10:00:00.000Z"))
    box.cycle()
    path.unlink()
    assert total(box.cycle()) == 4.0


def should_not_double_count_when_scan_state_is_lost(box):
    box.write("p/a.jsonl", message("m1", "2026-11-01T10:00:00.000Z"))
    box.cycle()
    tally.SCAN_STATE_FILE.unlink()
    box.write("p/a.jsonl", message("m2", "2026-11-02T10:00:00.000Z"))
    assert total(box.cycle()) == 8.0


def should_restore_from_backup_when_ledger_is_lost(box):
    box.write("p/a.jsonl", message("m1", "2026-11-01T10:00:00.000Z"))
    box.cycle()
    tally.LEDGER_FILE.unlink()
    box.write("p/a.jsonl", message("m2", "2026-11-02T10:00:00.000Z"))
    assert total(box.cycle()) == 8.0


def should_keep_past_prices_when_prices_change(box):
    box.write("p/a.jsonl", message("m1", "2026-11-01T10:00:00.000Z"))
    box.cycle()
    old = tally.PRICES[OPUS]
    tally.PRICES[OPUS] = (40.0,) + old[1:]
    try:
        box.write("p/a.jsonl", message("m2", "2026-11-02T10:00:00.000Z"))
        assert total(box.cycle()) == 4.0 + 40.0
    finally:
        tally.PRICES[OPUS] = old


def should_read_transcripts_when_path_exceeds_windows_limit(box):
    deep = "/".join(["a-very-long-folder-name-for-a-claude-desktop-session"] * 5) + "/s.jsonl"
    box.write(deep, message("m1", "2026-11-01T10:00:00.000Z"))
    assert total(box.cycle()) == 4.0


def should_migrate_when_only_a_pre_1_0_cache_exists(box):
    tally.APP_DIR.mkdir(parents=True)
    path = box.write("p/a.jsonl", message("m1", "2026-11-01T10:00:00.000Z"))
    legacy = {"version": 5, "offsets": {str(path): path.stat().st_size}, "seen": ["m1:req_m1"],
              "unpriced": [], "daily": {"2026-11-01": {OPUS: 4.0}}}
    tally.LEGACY_CACHE_FILE.write_text(json.dumps(legacy), encoding="utf-8")
    assert total(box.cycle()) == 4.0
    assert not tally.LEGACY_CACHE_FILE.exists() and tally.LEDGER_FILE.exists()


def should_apply_multipliers_when_fast_mode_or_us_residency(box):
    box.write("p/a.jsonl", message("m1", "2026-11-01T10:00:00.000Z", speed="fast", inference_geo="us"))
    assert total(box.cycle()) == round(4.0 * 2 * 1.1, 6)


TESTS = [obj for name, obj in dict(globals()).items() if name.startswith("should_")]


def test_all():
    for check in TESTS:
        run(check)


if __name__ == "__main__":
    for check in TESTS:
        run(check)
        print("ok ", check.__name__)
    print(f"{len(TESTS)} checks passed")
