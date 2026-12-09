"""Tally: what your Claude Code usage would cost at Claude API prices.

A small always-on-top Windows widget. It reads Claude Code's local transcripts
(~/.claude/projects/**/*.jsonl), prices every response at the first-party API list price
and keeps a daily history in ~/.tally. No account, no telemetry: the only network request
is an optional check for new releases of this project on GitHub.

    Tally.exe                 show the widget (a second launch brings the open one to front)
    Tally.exe --setup         add the Claude Code SessionStart hook that opens Tally (run by the installer)
    Tally.exe --remove-hook   remove that hook (run by the uninstaller)
    Tally.exe --exit          close the running widget (run by the installer before replacing files)
    Tally.exe --demo          sample data, for screenshots; reads and writes nothing
"""
import ctypes
import hashlib
import json
import locale
import os
import random
import shutil
import socket
import subprocess
import sys
import threading
import tkinter as tk
import urllib.request
import webbrowser
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tkinter import messagebox

try:
    from _version import VERSION  # written by installer/build.ps1
except ImportError:
    VERSION = "0.0.0"

APP_NAME = "Tally"
REPO = "Yurcek/Tally"
REPO_URL = f"https://github.com/{REPO}"
KOFI_URL = "https://ko-fi.com/yurcek"
LATEST_RELEASE_API = f"https://api.github.com/repos/{REPO}/releases/latest"
FROZEN = getattr(sys, "frozen", False)

# Data lives under the home folder, not AppData: the packaged (MSIX) Claude app redirects AppData writes of
# everything it starts, the SessionStart hook included, which would split the history into two copies.
APP_DIR = Path.home() / ".tally"
LEGACY_DIRS = [Path.home() / ".claude-cost-widget"]  # pre-release name of this project
LEDGER_FILE = APP_DIR / "ledger.json"  # the history: small, irreplaceable, backed up monthly
SCAN_STATE_FILE = APP_DIR / "scan-state.json"  # what was already read: rebuildable
BACKUP_DIR = APP_DIR / "backups"
LEGACY_CACHE_FILE = APP_DIR / "cache.json"  # pre-1.0 single-file format, migrated on load
CONFIG_FILE = APP_DIR / "config.json"
UPDATE_DIR = APP_DIR / "updates"

CLAUDE_DIR = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
PROJECTS_DIR = CLAUDE_DIR / "projects"
SETTINGS_FILE = CLAUDE_DIR / "settings.json"
HOOK_MARKERS = ("Tally.exe", "ClaudeCostWidget.exe")
HOOK_TIMEOUT_S = 15
LEGACY_SHORTCUT = (Path(os.environ.get("APPDATA", Path.home())) / "Microsoft" / "Windows" / "Start Menu"
                   / "Programs" / "Claude Cost Widget.lnk")

RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
LANG_DIR = RESOURCE_DIR / "lang"
ASSETS_DIR = RESOURCE_DIR / "assets"
LANGUAGES = {"en": "English", "it": "Italiano", "fr": "Français", "es": "Español", "de": "Deutsch",
             "zh-Hans": "简体中文", "ja": "日本語", "ru": "Русский"}

LONG_PATH_PREFIX = "\\\\?\\"
SINGLE_INSTANCE_PORT = 47831
SINGLE_INSTANCE_MUTEX = "Tally.SingleInstance"  # checked by the installer (installer/Tally.iss)
REFRESH_MS = 60_000
UPDATE_CHECK_MS = 6 * 3600 * 1000
UPDATE_CLEANUP_DELAY_MS = 60_000
HTTP_TIMEOUT_S = 30
SPARK_DAYS = 14

# ---------------------------------------------------------------- pricing

MTOK = 1_000_000
WEB_SEARCH_USD = 0.01  # $10 per 1,000 searches
FAST_MODE_MULTIPLIER = 2.0  # every model with fast mode charges 2x
US_DATA_RESIDENCY_MULTIPLIER = 1.1  # inference_geo "us"
HAIKU_55_TIER_THRESHOLD = 100_000

# USD per million tokens: input, output, cache write 5m, cache write 1h, cache read.
# First-party Claude API list prices, platform.claude.com/docs/en/about-claude/pricing
# (checked 2026-12-09). Longest prefix wins.
# Each message is priced once, when counted: editing a price changes the future, never the history.
PRICES = {
    "claude-fable-5-2": (8.0, 40.0, 10.0, 16.0, 0.20),
    "claude-mythos-5-2": (8.0, 40.0, 10.0, 16.0, 0.20),
    "claude-fable-5-1": (10.0, 50.0, 12.5, 20.0, 0.25),
    "claude-mythos-5-1": (10.0, 50.0, 12.5, 20.0, 0.25),
    "claude-fable-5": (10.0, 50.0, 12.5, 20.0, 1.00),
    "claude-mythos-5": (10.0, 50.0, 12.5, 20.0, 1.00),
    "claude-opus-5-5": (4.0, 20.0, 5.0, 8.0, 0.20),
    "claude-opus-5": (5.0, 25.0, 6.25, 10.0, 0.50),
    "claude-opus-4-8": (5.0, 25.0, 6.25, 10.0, 0.50),
    "claude-opus-4-7": (5.0, 25.0, 6.25, 10.0, 0.50),
    "claude-opus-4-6": (5.0, 25.0, 6.25, 10.0, 0.50),
    "claude-opus-4-5": (5.0, 25.0, 6.25, 10.0, 0.50),
    "claude-opus-4": (15.0, 75.0, 18.75, 30.0, 1.50),
    "claude-sonnet-5-5": (2.0, 10.0, 2.5, 4.0, 0.10),
    "claude-sonnet-5": (2.0, 10.0, 2.5, 4.0, 0.20),
    "claude-sonnet-4": (3.0, 15.0, 3.75, 6.0, 0.30),
    "claude-haiku-5-5": (0.10, 0.50, 0.125, 0.20, 0.01),
    "claude-haiku-4-5": (1.0, 5.0, 1.25, 2.0, 0.10),
}
HAIKU_55_LONG = (0.50, 2.50, 0.625, 1.0, 0.05)
FALLBACK_MODEL = "claude-opus-5-5"


def resolve_prices(model, prompt_tokens):
    """Return (prices, known) for a model id; unknown models use the fallback model's prices."""
    if model.startswith("claude-haiku-5-5") and prompt_tokens > HAIKU_55_TIER_THRESHOLD:
        return HAIKU_55_LONG, True
    best = max((p for p in PRICES if model.startswith(p)), key=len, default=None)
    if best is None:
        return PRICES[FALLBACK_MODEL], False
    return PRICES[best], True


def price_usage(model, usage):
    """Return (usd, known_price) for one API response's usage block."""
    inp = usage.get("input_tokens") or 0
    out = usage.get("output_tokens") or 0
    read = usage.get("cache_read_input_tokens") or 0
    creation = usage.get("cache_creation") or {}
    w1h = creation.get("ephemeral_1h_input_tokens") or 0
    w5m = creation.get("ephemeral_5m_input_tokens")
    if w5m is None:
        w5m = (usage.get("cache_creation_input_tokens") or 0) - w1h
    prices, known = resolve_prices(model, inp + read + w5m + w1h)
    p_in, p_out, p_w5, p_w1, p_rd = prices
    cost = (inp * p_in + out * p_out + w5m * p_w5 + w1h * p_w1 + read * p_rd) / MTOK
    if usage.get("speed") == "fast":
        cost *= FAST_MODE_MULTIPLIER
    if usage.get("inference_geo") == "us":
        cost *= US_DATA_RESIDENCY_MULTIPLIER
    searches = (usage.get("server_tool_use") or {}).get("web_search_requests") or 0
    return cost + searches * WEB_SEARCH_USD, known


def usd(v):
    return f"${v:,.2f}" if v < 10_000 else f"${v:,.0f}"


# ---------------------------------------------------------------- translations

class I18n:
    """Strings from lang/<code>.json; anything missing falls back to English, then to the key."""

    def __init__(self):
        self.english = self._load("en")
        self.strings = self.english
        self.code = "en"

    @staticmethod
    def _load(code):
        try:
            return json.loads((LANG_DIR / f"{code}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def use(self, code):
        self.code = code if code in LANGUAGES else "en"
        self.strings = self.english if self.code == "en" else self._load(self.code)

    def __call__(self, key, **values):
        text = self.strings.get(key) or self.english.get(key) or key
        return text.format(**values) if values else text


T = I18n()


def system_language():
    """Windows display language mapped to one of LANGUAGES, else English."""
    try:
        name = locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), "")
    except (AttributeError, OSError):
        name = locale.getlocale()[0] or ""
    if name.startswith("zh"):
        return "zh-Hans"
    code = name.split("_")[0]
    return code if code in LANGUAGES else "en"


# ---------------------------------------------------------------- storage

def read_json(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def write_json(path, data, indent=None):
    """Atomic write: a crash leaves the previous file intact."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(path).with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=indent, ensure_ascii=False, separators=None if indent else (",", ":")),
                   encoding="utf-8")
    os.replace(tmp, path)


def migrate_legacy_dir():
    """Bring the history over from the project's pre-release folder, once."""
    if LEDGER_FILE.exists() or LEGACY_CACHE_FILE.exists():
        return
    for old in LEGACY_DIRS:
        if not ((old / "ledger.json").exists() or (old / "cache.json").exists()):
            continue
        APP_DIR.mkdir(parents=True, exist_ok=True)
        for name in ("ledger.json", "scan-state.json", "cache.json", "config.json"):
            if (old / name).exists():
                shutil.copy2(old / name, APP_DIR / name)
        if (old / "backups").is_dir():
            shutil.copytree(old / "backups", BACKUP_DIR, dirs_exist_ok=True)
        return


def latest_backup():
    for path in sorted(BACKUP_DIR.glob("ledger-*.json"), reverse=True):
        data = read_json(path)
        if data and "daily" in data:
            return data
    return None


def utc_iso(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


class Ledger:
    """De-duplicated cost history keyed by local day and model, fed incrementally from the transcripts.

    History (daily, unpriced, last_ts) survives deleted transcripts. Scan state (offsets, seen) is disposable:
    when it is missing or out of step with the history, the next scan rebuilds it and only counts messages
    newer than last_ts, so nothing is counted twice.
    """

    def __init__(self):
        self.offsets = {}
        self.seen = set()
        self.unpriced = set()
        self.daily = defaultdict(lambda: defaultdict(float))
        self.last_ts = ""  # newest message timestamp counted (ISO, UTC)
        self.recover_until = None  # while rebuilding scan state: messages up to here are already counted
        self.migrated_legacy = False
        self.read_only = False
        self.lock = threading.Lock()
        self.dirty = False

    @classmethod
    def load(cls):
        led = cls()
        history = read_json(LEDGER_FILE)
        legacy = read_json(LEGACY_CACHE_FILE) if history is None else None
        if history is None and legacy is not None and "daily" in legacy:
            # Pre-1.0 cache: history and scan state were saved together, so both are consistent.
            history = dict(legacy, last_ts=utc_iso(LEGACY_CACHE_FILE.stat().st_mtime))
            state = {"last_ts": history["last_ts"], "offsets": legacy.get("offsets", {}),
                     "seen": legacy.get("seen", [])}
            led.migrated_legacy = led.dirty = True
        else:
            history = history or latest_backup() or {}
            state = read_json(SCAN_STATE_FILE) or {}
        for day, models in history.get("daily", {}).items():
            led.daily[day].update(models)
        led.unpriced = set(history.get("unpriced", []))
        led.last_ts = history.get("last_ts", "")
        if state.get("last_ts") == led.last_ts:
            led.offsets, led.seen = state.get("offsets", {}), set(state.get("seen", []))
        elif led.daily:
            led.recover_until = led.last_ts
        return led

    @classmethod
    def demo(cls, days=150, seed=7):
        """Plausible sample history for screenshots."""
        led = cls()
        led.read_only = True
        rng = random.Random(seed)
        mix = (("claude-opus-5-5", 0.68), ("claude-sonnet-5-5", 0.22), ("claude-fable-5-2", 0.10))
        today = date.today()
        for back in range(days):
            day = today - timedelta(days=back)
            if day.weekday() >= 5 and rng.random() < 0.6:
                continue
            spend = rng.uniform(25, 95) * (1.6 if back < 45 else 1.0)
            for model, share in mix:
                led.daily[day.isoformat()][model] = spend * share * rng.uniform(0.7, 1.3)
        return led

    def save(self):
        if not self.dirty or self.read_only:
            return
        with self.lock:
            history = {"last_ts": self.last_ts, "unpriced": sorted(self.unpriced),
                       "daily": {d: dict(m) for d, m in self.daily.items()}}
            state = {"last_ts": self.last_ts, "offsets": dict(self.offsets), "seen": sorted(self.seen)}
            self.dirty = False
        write_json(LEDGER_FILE, history)  # history first: a crash before the state only triggers a rebuild
        write_json(SCAN_STATE_FILE, state)
        self._backup(history)
        if self.migrated_legacy:
            LEGACY_CACHE_FILE.unlink(missing_ok=True)
            self.migrated_legacy = False

    @staticmethod
    def _backup(history):
        """Keep one copy per month, refreshed at most once a day; past months stay frozen."""
        target = BACKUP_DIR / f"ledger-{datetime.now():%Y-%m}.json"
        today = datetime.now().date()
        if not target.exists() or datetime.fromtimestamp(target.stat().st_mtime).date() != today:
            write_json(target, history)

    def scan(self):
        if self.read_only or not PROJECTS_DIR.is_dir():
            return
        # "\\?\" lifts Windows' 260-char path limit: Claude Desktop session folders can exceed it.
        # os.walk skips unreadable folders instead of aborting the whole scan.
        root = LONG_PATH_PREFIX + os.path.abspath(PROJECTS_DIR) if os.name == "nt" else str(PROJECTS_DIR)
        for dirpath, _dirs, files in os.walk(root):
            for name in files:
                if name.endswith(".jsonl"):
                    self._scan_file(os.path.join(dirpath, name))
        self.recover_until = None  # scan state rebuilt

    def _scan_file(self, path):
        key = path.removeprefix(LONG_PATH_PREFIX)
        try:
            size = os.stat(path).st_size
        except OSError:
            return
        start = self.offsets.get(key, 0)
        if size < start:
            start = 0  # file was rewritten
        if size != start:
            self.offsets[key] = self._parse(path, start)
            self.dirty = True

    def _parse(self, path, start):
        with open(path, "rb") as fh:
            fh.seek(start)
            pos = start
            for raw in fh:
                if not raw.endswith(b"\n"):
                    break  # partial line still being written
                pos += len(raw)
                if b'"output_tokens"' in raw and b'"assistant"' in raw:
                    self._ingest(raw)
        return pos

    def _ingest(self, raw):
        try:
            rec = json.loads(raw)
        except ValueError:
            return
        msg = rec.get("message")
        if not isinstance(msg, dict) or not isinstance(msg.get("usage"), dict):
            return
        model = msg.get("model") or ""
        if not model.startswith("claude"):
            return  # e.g. "<synthetic>" local messages
        dedup = f"{msg.get('id')}:{rec.get('requestId')}"
        ts = rec.get("timestamp")
        if dedup in self.seen or not ts:
            return
        if self.recover_until is not None and ts <= self.recover_until:
            with self.lock:
                self.seen.add(dedup)  # already in the history: rebuild scan state only
            return
        try:
            day = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone().strftime("%Y-%m-%d")
        except ValueError:
            return
        cost, known = price_usage(model, msg["usage"])
        with self.lock:
            self.seen.add(dedup)
            self.daily[day][model] += cost
            self.last_ts = max(self.last_ts, ts)
            if not known:
                self.unpriced.add(model)

    def summary(self):
        today = datetime.now().date()
        month_prefix = today.strftime("%Y-%m")
        d30 = (today - timedelta(days=29)).isoformat()
        tot = {"today": 0.0, "month": 0.0, "d30": 0.0, "all": 0.0}
        by_model = defaultdict(float)
        with self.lock:
            for day, models in self.daily.items():
                usd_day = sum(models.values())
                tot["all"] += usd_day
                if day >= d30:
                    tot["d30"] += usd_day
                if day == today.isoformat():
                    tot["today"] += usd_day
                if day.startswith(month_prefix):
                    tot["month"] += usd_day
                    for m, v in models.items():
                        by_model[m] += v
            tot["first_day"] = min(self.daily) if self.daily else None
            tot["unpriced"] = sorted(self.unpriced)
            tot["spark"] = [sum(self.daily.get((today - timedelta(days=back)).isoformat(), {}).values())
                            for back in range(SPARK_DAYS - 1, -1, -1)]
        tot["top"] = sorted(by_model.items(), key=lambda kv: -kv[1])[:3]
        return tot

    def monthly(self):
        """Return [(YYYY-MM, usd, active_days, top_model)] oldest first."""
        months = defaultdict(lambda: [0.0, 0, defaultdict(float)])
        with self.lock:
            for day, models in self.daily.items():
                row = months[day[:7]]
                row[0] += sum(models.values())
                row[1] += 1
                for m, v in models.items():
                    row[2][m] += v
        return [(mon, usd_m, days, max(by_m, key=by_m.get)) for mon, (usd_m, days, by_m) in sorted(months.items())]


# ---------------------------------------------------------------- config

DEFAULT_CONFIG = {"plan_name": "", "plan_usd_month": 0.0, "x": None, "y": None, "topmost": True,
                  "language": "auto", "check_updates": True}


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    cfg.update(read_json(CONFIG_FILE) or {})
    return cfg


def save_config(cfg):
    write_json(CONFIG_FILE, cfg, indent=2)


# ---------------------------------------------------------------- Claude Code hook

def hook_command(exe):
    """Fire-and-forget launch through PowerShell, so the hook returns at once from cmd or Git Bash alike."""
    return ("powershell -NoProfile -NonInteractive -WindowStyle Hidden -Command "
            f"\"Start-Process -FilePath '{exe}'\"")


def read_settings():
    return json.loads(SETTINGS_FILE.read_text(encoding="utf-8")) if SETTINGS_FILE.exists() else {}


def write_settings(settings):
    if SETTINGS_FILE.exists():
        shutil.copy2(SETTINGS_FILE, SETTINGS_FILE.with_name("settings.json.bak-tally"))
    write_json(SETTINGS_FILE, settings, indent=2)


def is_our_group(group):
    return any(m in (h.get("command") or "") for h in group.get("hooks", []) for m in HOOK_MARKERS)


def set_hook(exe):
    """Replace our SessionStart hook (or remove it when exe is None), leaving everything else untouched."""
    settings = read_settings()
    hooks = settings.get("hooks", {})
    groups = [g for g in hooks.get("SessionStart", []) if not is_our_group(g)]
    if exe:
        groups.append({"hooks": [{"type": "command", "command": hook_command(exe), "timeout": HOOK_TIMEOUT_S}]})
    if groups:
        settings.setdefault("hooks", {})["SessionStart"] = groups
    elif "SessionStart" in hooks:
        del hooks["SessionStart"]
        if not hooks:
            del settings["hooks"]
    write_settings(settings)


def setup():
    """Installer step: hook Tally to Claude Code and retire the pre-release widget."""
    set_hook(Path(sys.executable).resolve() if FROZEN else None)
    LEGACY_SHORTCUT.unlink(missing_ok=True)
    subprocess.run(["taskkill", "/IM", "ClaudeCostWidget.exe", "/F"], capture_output=True,
                   creationflags=subprocess.CREATE_NO_WINDOW, check=False)


# ---------------------------------------------------------------- updates

def parse_version(text):
    try:
        return tuple(int(part) for part in text.lstrip("v").split(".")[:3])
    except ValueError:
        return (0,)


def http_get(url, timeout=HTTP_TIMEOUT_S):
    req = urllib.request.Request(url, headers={"User-Agent": f"Tally/{VERSION}",
                                               "Accept": "application/vnd.github+json"})
    return urllib.request.urlopen(req, timeout=timeout)


def find_update():
    """Latest published release if newer than this build and it carries a checksummed x64 installer."""
    with http_get(LATEST_RELEASE_API) as resp:
        release = json.load(resp)
    version = (release.get("tag_name") or "").lstrip("v")
    if parse_version(version) <= parse_version(VERSION):
        return None
    name = f"Tally-Setup-{version}-x64.exe"
    asset = next((a for a in release.get("assets", []) if a.get("name") == name), None)
    digest = (asset or {}).get("digest") or ""
    if not digest.startswith("sha256:"):
        return None
    return {"version": version, "url": asset["browser_download_url"], "size": asset.get("size"),
            "sha256": digest.removeprefix("sha256:").lower(), "name": name}


def download_update(info):
    """Download the installer to ~/.tally/updates and check its size and SHA-256 before returning it."""
    UPDATE_DIR.mkdir(parents=True, exist_ok=True)
    target = UPDATE_DIR / info["name"]
    sha = hashlib.sha256()
    with http_get(info["url"], timeout=120) as resp, open(target, "wb") as out:
        while chunk := resp.read(1 << 16):
            sha.update(chunk)
            out.write(chunk)
    if (info["size"] and target.stat().st_size != info["size"]) or sha.hexdigest() != info["sha256"]:
        target.unlink(missing_ok=True)
        raise ValueError("checksum mismatch")
    return target


def clean_updates():
    """Delete installers left by earlier updates; one still running stays until the next start."""
    for path in UPDATE_DIR.glob("*"):
        try:
            path.unlink()
        except OSError:
            pass


def run_installer(path):
    """Start the installer outside the Claude app's sandbox, so it updates the real install folder.

    When Claude's hook opened Tally, Tally runs inside the packaged app's container, where writes to AppData
    are redirected. A process created through WMI starts outside it.
    """
    args = f'"{path}" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /UPDATE=1'
    script = ("Invoke-CimMethod -ClassName Win32_Process -MethodName Create "
              f"-Arguments @{{CommandLine='{args.replace(chr(39), chr(39) * 2)}'}} | Out-Null")
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                   creationflags=subprocess.CREATE_NO_WINDOW, check=True, timeout=60)


# ---------------------------------------------------------------- single instance

def send_command(cmd=b""):
    """Send a command to the running widget; return False when none is running."""
    with socket.socket() as probe:
        probe.settimeout(0.5)
        if probe.connect_ex(("127.0.0.1", SINGLE_INSTANCE_PORT)) != 0:
            return False
        if cmd:
            probe.sendall(cmd)
        return True


# ---------------------------------------------------------------- widget

BG, CARD, FG, MUTED, ACCENT, ACCENT_DIM, WARN, BORDER = (
    "#111318", "#171a21", "#f2f4f7", "#8b93a1", "#3ddc97", "#1f6b4c", "#ffb547", "#262a33")
FONT = "Segoe UI"


class Widget:
    def __init__(self, root, ledger, demo=False):
        self.root = root
        self.ledger = ledger
        self.demo = demo
        self.cfg = load_config()
        if demo:  # TALLY_LANG picks the language for screenshots
            self.cfg.update(plan_name="Max 5x", plan_usd_month=100.0, x=None, y=None,
                            language=os.environ.get("TALLY_LANG", "auto"))
        T.use(system_language() if self.cfg["language"] == "auto" else self.cfg["language"])
        self.scale = root.winfo_fpixels("1i") / 96
        self.scanning = False
        self.update_info = None
        self.status_text = ""

        root.overrideredirect(True)
        root.configure(bg=BORDER)
        root.attributes("-topmost", bool(self.cfg["topmost"]))
        self.icon = self._image("tally-20.png")
        window_icon = self._image("tally-64.png")
        if window_icon:
            root.iconphoto(True, window_icon)
        self.build()
        self._place()
        self._round_corners()
        if not demo:
            self.refresh()
            # Later than start-up: after an update, the installer that restarted Tally may still be exiting.
            self.root.after(UPDATE_CLEANUP_DELAY_MS, clean_updates)
            if FROZEN and self.cfg["check_updates"]:
                self.root.after(5000, self.check_updates)

    # ---- layout
    def px(self, value):
        return int(value * self.scale)

    def _image(self, name):
        try:
            return tk.PhotoImage(file=str(ASSETS_DIR / name))
        except tk.TclError:
            return None

    def build(self):
        for child in self.root.winfo_children():
            child.destroy()
        frame = tk.Frame(self.root, bg=BG, padx=self.px(16), pady=self.px(12))
        frame.pack(padx=1, pady=1)
        head = tk.Frame(frame, bg=BG)
        head.pack(fill="x")
        if self.icon:
            tk.Label(head, image=self.icon, bg=BG).pack(side="left", padx=(0, self.px(6)))
        tk.Label(head, text=APP_NAME, bg=BG, fg=FG, font=(FONT, 10, "bold")).pack(side="left")
        tk.Label(head, text=T("widget.subtitle"), bg=BG, fg=MUTED, font=(FONT, 9)).pack(side="left",
                                                                                       padx=(self.px(6), 0))
        self.month = self._label(frame, "…", ACCENT, 26, bold=True, pady=(self.px(6), 0))
        self.month_caption = self._label(frame, "", MUTED, 9)
        self.ratio = self._label(frame, "", FG, 10, bold=True, pady=(self.px(2), 0))
        self.spark = tk.Canvas(frame, bg=BG, height=self.px(34), width=self.px(236), highlightthickness=0)
        self.spark.pack(pady=(self.px(8), 0))
        tk.Frame(frame, bg=BORDER, height=1).pack(fill="x", pady=self.px(8))
        self.rows = {}
        for key in ("today", "d30", "all"):
            row = tk.Frame(frame, bg=BG)
            row.pack(fill="x")
            tk.Label(row, text=T(f"widget.{key}"), bg=BG, fg=MUTED, font=(FONT, 10)).pack(side="left")
            self.rows[key] = tk.Label(row, text="…", bg=BG, fg=FG, font=(FONT, 10, "bold"))
            self.rows[key].pack(side="right")
        self.models = self._label(frame, "", MUTED, 8, justify="left", pady=(self.px(6), 0))
        self.warning = self._label(frame, "", WARN, 8)
        self.update_label = self._label(frame, "", ACCENT, 9, bold=True, pady=(self.px(4), 0))
        self.update_label.config(cursor="hand2")
        self.update_label.bind("<Button-1>", lambda _e: self.install_update())
        self.status = self._label(frame, self.status_text, MUTED, 8, pady=(self.px(4), 0))
        self.build_menu()
        for widget in self._all_widgets(frame):
            if widget is not self.update_label:
                widget.bind("<ButtonPress-1>", self._drag_start)
                widget.bind("<B1-Motion>", self._drag_move)
                widget.bind("<ButtonRelease-1>", self._drag_end)
            widget.bind("<Button-3>", lambda e: self.menu.tk_popup(e.x_root, e.y_root))
        self.render()

    def build_menu(self):
        self.menu = tk.Menu(self.root, tearoff=0)
        self.menu.add_command(label=T("menu.refresh"), command=self.refresh_now)
        self.menu.add_command(label=T("menu.history"), command=self.show_months)
        self.menu.add_command(label=T("menu.plan"), command=self.edit_plan)
        self.menu.add_separator()
        self.topmost_var = tk.BooleanVar(value=bool(self.cfg["topmost"]))
        self.menu.add_checkbutton(label=T("menu.topmost"), variable=self.topmost_var, command=self.toggle_topmost)
        languages = tk.Menu(self.menu, tearoff=0)
        self.language_var = tk.StringVar(value=self.cfg["language"])
        languages.add_radiobutton(label=T("menu.language.auto"), value="auto", variable=self.language_var,
                                  command=self.set_language)
        languages.add_separator()
        for code, name in LANGUAGES.items():
            languages.add_radiobutton(label=name, value=code, variable=self.language_var, command=self.set_language)
        self.menu.add_cascade(label=T("menu.language"), menu=languages)
        self.updates_var = tk.BooleanVar(value=bool(self.cfg["check_updates"]))
        self.menu.add_checkbutton(label=T("menu.updates"), variable=self.updates_var, command=self.toggle_updates)
        self.menu.add_separator()
        self.menu.add_command(label=T("menu.kofi"), command=lambda: webbrowser.open(KOFI_URL))
        self.menu.add_command(label=T("menu.github", version=VERSION), command=lambda: webbrowser.open(REPO_URL))
        self.menu.add_separator()
        self.menu.add_command(label=T("menu.close"), command=self.root.destroy)

    def _label(self, parent, text, color, size, bold=False, justify="center", pady=0):
        lbl = tk.Label(parent, text=text, bg=BG, fg=color, justify=justify,
                       font=(FONT, size, "bold" if bold else "normal"))
        lbl.pack(fill="x", pady=pady)
        return lbl

    def _all_widgets(self, w):
        yield w
        for c in w.winfo_children():
            yield from self._all_widgets(c)

    def _place(self):
        self.root.update_idletasks()
        w, h = self.root.winfo_reqwidth(), self.root.winfo_reqheight()
        x = self.cfg["x"] if self.cfg["x"] is not None else self.root.winfo_screenwidth() - w - self.px(24)
        y = self.cfg["y"] if self.cfg["y"] is not None else self.px(60)
        left, top, width, height = self._desktop()
        # Keep it on the desktop, which spans every monitor and can start at negative coordinates.
        x = min(max(left, x), left + width - w)
        y = min(max(top, y), top + height - h)
        self.root.geometry(f"+{x}+{y}")

    def _desktop(self):
        """Bounds of the virtual desktop (all monitors); the primary screen where that isn't available."""
        try:
            metric = ctypes.windll.user32.GetSystemMetrics
            bounds = metric(76), metric(77), metric(78), metric(79)  # SM_X/Y/CX/CYVIRTUALSCREEN
            if bounds[2] > 0 and bounds[3] > 0:
                return bounds
        except (AttributeError, OSError):
            pass
        return 0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight()

    @staticmethod
    def _dwm(window, attribute, value):
        """Set a Windows DWM window attribute; silently ignored where unsupported."""
        try:
            window.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
            data = ctypes.c_int(value)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(data), ctypes.sizeof(data))
        except (AttributeError, OSError):
            pass

    def _round_corners(self):
        self._dwm(self.root, 33, 2)  # DWMWA_WINDOW_CORNER_PREFERENCE = DWMWCP_ROUND (Windows 11)

    # ---- interaction
    def _drag_start(self, e):
        self._dx, self._dy = e.x_root - self.root.winfo_x(), e.y_root - self.root.winfo_y()

    def _drag_move(self, e):
        self.root.geometry(f"+{e.x_root - self._dx}+{e.y_root - self._dy}")

    def _drag_end(self, _e):
        self.cfg["x"], self.cfg["y"] = self.root.winfo_x(), self.root.winfo_y()
        self.save_cfg()

    def save_cfg(self):
        if not self.demo:
            save_config(self.cfg)

    def toggle_topmost(self):
        self.cfg["topmost"] = self.topmost_var.get()
        self.root.attributes("-topmost", self.cfg["topmost"])
        self.save_cfg()

    def toggle_updates(self):
        self.cfg["check_updates"] = self.updates_var.get()
        self.save_cfg()
        if self.cfg["check_updates"]:
            self.check_updates()

    def set_language(self):
        self.cfg["language"] = self.language_var.get()
        self.save_cfg()
        T.use(system_language() if self.cfg["language"] == "auto" else self.cfg["language"])
        self.build()

    def listen(self, guard):
        """Serve commands from later launches: b"show" brings the widget to front, b"quit" closes it."""
        while True:
            try:
                conn, _ = guard.accept()
            except OSError:
                return
            with conn:
                conn.settimeout(1)
                try:
                    cmd = conn.recv(16)
                except OSError:
                    cmd = b""
            if cmd == b"quit":
                self.root.after(0, self.root.destroy)
            elif cmd == b"show":
                self.root.after(0, self.show)

    def show(self):
        self.root.deiconify()
        self._place()
        self.root.attributes("-topmost", True)
        self.root.lift()
        self.root.focus_force()
        if not self.cfg["topmost"]:
            self.root.after(1500, lambda: self.root.attributes("-topmost", False))

    def dialog(self, title):
        dlg = tk.Toplevel(self.root, bg=BG, padx=self.px(16), pady=self.px(12))
        dlg.title(title)
        dlg.attributes("-topmost", True)
        dlg.resizable(False, False)
        self._dwm(dlg, 20, 1)  # DWMWA_USE_IMMERSIVE_DARK_MODE: dark title bar
        return dlg

    def edit_plan(self):
        dlg = self.dialog(T("plan.title"))
        tk.Label(dlg, text=T("plan.hint"), bg=BG, fg=MUTED, font=(FONT, 9), justify="left",
                 wraplength=self.px(300)).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, self.px(8)))
        entries = {}
        for row, (key, value) in enumerate((("plan.name", self.cfg["plan_name"]),
                                            ("plan.price", self.cfg["plan_usd_month"])), start=1):
            tk.Label(dlg, text=T(key), bg=BG, fg=FG, font=(FONT, 10)).grid(row=row, column=0, sticky="w")
            entry = tk.Entry(dlg, width=18, font=(FONT, 10), bg=CARD, fg=FG, insertbackground=FG, relief="flat",
                             highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACCENT)
            entry.insert(0, str(value))
            entry.grid(row=row, column=1, pady=self.px(2), padx=(self.px(8), 0))
            entries[key] = entry

        def save():
            try:
                self.cfg["plan_usd_month"] = max(0.0, float(entries["plan.price"].get().replace(",", ".")))
            except ValueError:
                entries["plan.price"].focus_set()
                return
            self.cfg["plan_name"] = entries["plan.name"].get().strip()
            self.save_cfg()
            dlg.destroy()
            self.render()

        tk.Button(dlg, text=T("plan.save"), command=save, bg=ACCENT, fg=BG, relief="flat", font=(FONT, 10, "bold"),
                  padx=self.px(14), activebackground=ACCENT).grid(row=3, column=1, sticky="e", pady=(self.px(10), 0))
        dlg.bind("<Return>", lambda _e: save())

    def show_months(self):
        rows = self.ledger.monthly()
        plan = float(self.cfg["plan_usd_month"] or 0)
        peak = max((r[1] for r in rows), default=0) or 1
        dlg = self.dialog(T("history.title"))
        headers = [T("history.month"), T("history.cost"), "", T("history.days"), T("history.model")]
        if plan:
            headers.append(T("history.vs_plan"))
        for col, text in enumerate(headers):
            tk.Label(dlg, text=text, bg=BG, fg=MUTED, font=(FONT, 9)).grid(row=0, column=col, sticky="w",
                                                                         padx=self.px(6))
        bar_w = self.px(160)
        for i, (mon, cost, days, top) in enumerate(reversed(rows), start=1):
            cells = [f"{mon[5:]}/{mon[:4]}", usd(cost), None, str(days), top.replace("claude-", "")]
            if plan:
                cells.append(f"{cost / plan:.1f}×")
            for col, text in enumerate(cells):
                if text is None:
                    bar = tk.Frame(dlg, bg=BG, width=bar_w, height=self.px(12))
                    bar.grid(row=i, column=col, padx=self.px(6))
                    tk.Frame(bar, bg=ACCENT, width=max(2, int(bar_w * cost / peak)), height=self.px(12)).place(x=0, y=0)
                    continue
                tk.Label(dlg, text=text, bg=BG, fg=FG if col == 1 else MUTED,
                         font=(FONT, 10, "bold" if col == 1 else "normal")).grid(
                    row=i, column=col, sticky="e" if col in (1, 3, 5) else "w", padx=self.px(6), pady=1)
        if rows:
            tk.Label(dlg, text=T("history.note", date=min(self.ledger.daily)), bg=BG, fg=MUTED,
                     font=(FONT, 8)).grid(row=len(rows) + 1, column=0, columnspan=len(headers), sticky="w",
                                          padx=self.px(6), pady=(self.px(8), 0))

    # ---- data
    def refresh(self):
        self.refresh_now()
        self.root.after(REFRESH_MS, self.refresh)

    def refresh_now(self):
        if self.scanning or self.demo:
            return
        self.scanning = True
        self.set_status(T("widget.scanning"))
        threading.Thread(target=self._scan_worker, daemon=True).start()

    def _scan_worker(self):
        error = None
        try:
            self.ledger.scan()
            self.ledger.save()
        except Exception as exc:  # keep the widget alive on any scan failure
            error = str(exc)
        self.root.after(0, lambda: self._scan_done(error))

    def _scan_done(self, error):
        self.scanning = False
        self.render()
        self.set_status(T("widget.error", message=error[:40]) if error
                        else T("widget.updated", time=datetime.now().strftime("%H:%M")))

    def set_status(self, text):
        self.status_text = text
        self.status.config(text=text)

    def render(self):
        s = self.ledger.summary()
        plan = float(self.cfg["plan_usd_month"] or 0)
        plan_name = self.cfg["plan_name"] or T("plan.default_name")
        self.month.config(text=usd(s["month"]))
        if plan > 0:
            self.month_caption.config(text=T("widget.month_plan", plan=plan_name, price=usd(plan)))
            diff = s["month"] - plan
            if diff >= 0:
                self.ratio.config(text=T("widget.ratio_over", ratio=f"{s['month'] / plan:.1f}", diff=usd(diff)),
                                  fg=FG)
            else:
                self.ratio.config(text=T("widget.ratio_under", diff=usd(-diff)), fg=WARN)
        else:
            self.month_caption.config(text=T("widget.month"))
            self.ratio.config(text=T("widget.set_plan"), fg=MUTED)
        for key, lbl in self.rows.items():
            lbl.config(text=usd(s[key]))
        self._draw_spark(s["spark"])
        top = "  ".join(f"{m.replace('claude-', '')} {usd(v)}" for m, v in s["top"])
        since = T("widget.since", date=s["first_day"]) if s["first_day"] else ""
        self.models.config(text="\n".join(t for t in (top, since) if t))
        unpriced = ", ".join(m.replace("claude-", "") for m in s["unpriced"])
        self._optional(self.warning, T("widget.unpriced", models=unpriced) if unpriced else "")
        self._optional(self.update_label, T("update.available", version=self.update_info["version"])
                       if self.update_info else "", pady=(self.px(4), 0))

    def _optional(self, label, text, pady=0):
        """Show a line only when it has something to say, so empty lines leave no gap."""
        label.config(text=text)
        if text:
            label.pack(fill="x", before=self.status, pady=pady)
        else:
            label.pack_forget()

    def _draw_spark(self, values):
        self.spark.delete("all")
        width, height = int(self.spark["width"]), int(self.spark["height"])
        peak = max(values) or 1
        gap = self.px(3)
        bar = (width - gap * (len(values) - 1)) / len(values)
        for i, value in enumerate(values):
            x = i * (bar + gap)
            h = max(self.px(2), (height - 1) * value / peak)
            color = ACCENT if i == len(values) - 1 else ACCENT_DIM
            self.spark.create_rectangle(x, height - h, x + bar, height, fill=color, outline="")

    # ---- updates
    def check_updates(self):
        if not self.cfg["check_updates"]:
            return
        threading.Thread(target=self._update_worker, daemon=True).start()
        self.root.after(UPDATE_CHECK_MS, self.check_updates)

    def _update_worker(self):
        try:
            info = find_update()
        except (OSError, ValueError):
            return  # offline or GitHub unavailable: try again at the next check
        self.root.after(0, lambda: self._set_update(info))

    def _set_update(self, info):
        self.update_info = info
        self.render()

    def install_update(self):
        info = self.update_info
        if not info or not messagebox.askyesno(APP_NAME, T("update.confirm", version=info["version"]),
                                               parent=self.root):
            return
        self.update_label.config(text=T("update.downloading"))

        def work():
            try:
                run_installer(download_update(info))
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                self.root.after(0, lambda: messagebox.showerror(APP_NAME, T("update.failed", message=exc),
                                                                parent=self.root))
                self.root.after(0, self.render)
                return
            self.root.after(0, self.root.destroy)  # the installer closes and restarts Tally anyway

        threading.Thread(target=work, daemon=True).start()


# ---------------------------------------------------------------- entry point

def enable_dpi_awareness():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass


def run_widget(demo=False):
    guard = None
    if not demo:
        guard = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            guard.bind(("127.0.0.1", SINGLE_INSTANCE_PORT))
            guard.listen(4)
        except OSError:
            send_command(b"show")  # already running: bring that one to front
            return
        try:  # lets the installer see that Tally is open; released when the process ends
            ctypes.windll.kernel32.CreateMutexW(None, False, SINGLE_INSTANCE_MUTEX)
        except (AttributeError, OSError):
            pass
        migrate_legacy_dir()
    enable_dpi_awareness()
    root = tk.Tk()
    root.title(APP_NAME)
    widget = Widget(root, Ledger.demo() if demo else Ledger.load(), demo=demo)
    if guard:
        threading.Thread(target=widget.listen, args=(guard,), daemon=True).start()
    root.mainloop()


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "--setup":
        setup()
    elif mode == "--remove-hook":
        set_hook(None)
    elif mode == "--exit":
        if send_command(b"quit"):
            deadline = datetime.now() + timedelta(seconds=5)
            while send_command() and datetime.now() < deadline:
                threading.Event().wait(0.2)
    else:
        run_widget(demo=mode == "--demo")


if __name__ == "__main__":
    main()
