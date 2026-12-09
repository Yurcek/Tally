<div align="center">

<img src="design/logo/exports/icon/icon-256.png" width="112" alt="Tally icon" />

# Tally

**What your Claude Code usage would cost on the API.**<br/>
A small always-on-top widget for Windows that prices every Claude Code response at the official API rates.

[![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D4?logo=windows11&logoColor=white)](#install)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![8 languages](https://img.shields.io/badge/languages-8-3DDC97?logo=googletranslate&logoColor=white)](#languages)
[![MIT license](https://img.shields.io/badge/license-MIT-30D158)](LICENSE)
[![Support on Ko-fi](https://img.shields.io/badge/Ko--fi-support-FF5E5B?logo=kofi&logoColor=white)](https://ko-fi.com/yurcek)

<img src="docs/images/hero.png" alt="The Tally widget and its monthly history" width="100%" />

**[Download for Windows](https://github.com/Yurcek/Tally/releases/latest)** · [Website](https://yurcek.github.io/Tally/)

</div>

On a Claude subscription you never see a bill, so it's hard to tell whether the plan is a bargain or a waste.
Tally reads the history that Claude Code already keeps on your PC, prices each response the way the API would,
and keeps a running total in the corner of your screen. It opens by itself when a Claude Code session starts.
No account, no API key, no telemetry.

## Highlights

- **This month at API prices**, in big numbers, and how many times your plan that is: *6.5× your plan (+$547)*.
- **A 14-day chart** and today, last 30 days, total, plus the models you used most this month.
- **Monthly history**: one row per month with a bar, active days, top model and the ratio to your plan.
- **Accurate pricing**: input, output, 5-minute and 1-hour cache writes, cache reads, per model; fast mode,
  US data residency and web search included; resumed and forked sessions counted once.
- **History that lasts**: costs are saved as they happen and stay even after Claude Code deletes old
  transcripts, with an automatic backup every month.
- **8 languages**, following Windows or picked from the menu.
- **One-click updates**: when a new release is out, Tally offers it and installs it in a few seconds.

## A closer look

<table>
  <tr>
    <td width="38%" valign="top">
      <img src="docs/images/widget.png" alt="The Tally widget" />
      <p><b>The widget</b><br/>Drag it anywhere, it remembers its place. Right-click for the menu: refresh,
      monthly history, your plan, always on top, language, updates.</p>
    </td>
    <td width="62%" valign="top">
      <img src="docs/images/history.png" alt="Monthly history window" />
      <p><b>Monthly history</b><br/>Every month since Tally started counting, with the ratio to your plan.
      Claude Code deletes old transcripts after a while; Tally keeps the totals.</p>
      <img src="docs/images/plan.png" alt="Your plan dialog" width="70%" />
      <p><b>Your plan</b><br/>Enter what you pay each month and Tally compares it with the API cost.</p>
    </td>
  </tr>
</table>

<sub>Screenshots use sample data.</sub>

## Install

**Requirements:** Windows 10 or 11, x64 (ARM PCs run it through emulation) and
[Claude Code](https://code.claude.com/docs) on the same PC.

1. Download `Tally-Setup-<version>-x64.exe` from the [latest release](https://github.com/Yurcek/Tally/releases/latest).
2. Run it. It installs per user, without administrator rights, to `%LocalAppData%\Programs\Tally`.
3. Right-click the widget → **Set your plan** and enter what you pay each month.

The installer adds a small [SessionStart hook](https://code.claude.com/docs/en/hooks) to
`%UserProfile%\.claude\settings.json`, so Tally opens whenever a Claude Code session starts (in the terminal,
in an IDE or in the Claude desktop app). Your other settings are left alone, and a copy of the file is saved next
to it as `settings.json.bak-tally`. You can also start Tally from the Start menu.

> **Windows SmartScreen** may warn about an unrecognized app, because the installer isn't code-signed yet:
> click **More info → Run anyway**. The installer is built from this repository by the
> [Release workflow](.github/workflows/release.yml), and GitHub shows its SHA-256 next to the download.

**Uninstall** from Settings → Apps → Installed apps → Tally. The hook is removed; your history stays in
`%UserProfile%\.tally` in case you reinstall. Delete that folder to remove it too.

## How it counts

Claude Code writes every response it gets, with its token counts, to `%UserProfile%\.claude\projects`. Tally
reads those files (only the new lines, once a minute) and prices each response at the first-party
[Claude API list price](https://platform.claude.com/docs/en/about-claude/pricing) of its model:

| Counted | How |
| --- | --- |
| Input, output | per model, per million tokens |
| Cache writes | 5-minute and 1-hour writes at their own rates |
| Cache reads | per model (some models have a deeper cache discount) |
| Fast mode | 2× on the models that offer it |
| US data residency | 1.1× when a request ran with `inference_geo: us` |
| Web search | $10 per 1,000 searches |
| Haiku 5.5 long prompts | the higher rate above 100K tokens, per request |

Each response is priced once, when Tally counts it, at the price in force then. When prices change, a new version
of Tally applies them from that day on and leaves your history as it was, just like a real bill.
A model Tally doesn't know yet is priced like Opus 5.5 and flagged in the widget.

**What it doesn't count:** chats on claude.ai or in the Claude apps (they leave no usage data on your PC),
Batch API discounts and anything Claude Code didn't record. The numbers are an estimate at list prices, not a bill.

## Languages

English · Italiano · Français · Español · Deutsch · 简体中文 · 日本語 · Русский

Tally follows the Windows display language, or pick one with right-click → **Language**: it switches instantly.

**Found a mistake or missing your language?** [Report it in two minutes](https://github.com/Yurcek/Tally/issues/new?template=translation.yml)
or fix it yourself: every language is a single JSON file, and [TRANSLATING.md](TRANSLATING.md) explains how.

## Your data

Everything stays on your PC, in `%UserProfile%\.tally`:

| File | What it is |
| --- | --- |
| `ledger.json` | Your history: cost per day and model. A few KB. |
| `backups/ledger-YYYY-MM.json` | One copy per month, refreshed daily during that month. |
| `scan-state.json` | What has already been read. Rebuilt automatically if it goes missing, without counting twice. |
| `config.json` | Position, plan, language, settings. |
| `updates/` | The installer of an update while it's being installed; deleted a minute after Tally restarts. |

If `ledger.json` gets damaged or deleted, Tally starts again from the latest backup and adds what's still in
Claude Code's transcripts.

## Privacy

Tally has no account, no telemetry and no analytics. It reads Claude Code's local files and never sends them
anywhere. It connects to the internet only to look for updates:

- **What**: one anonymous request to the GitHub API for this repository's latest release, at startup and every
  6 hours. Like any web request it carries your IP address and a `Tally/<version>` user agent; nothing about you
  or your usage is sent. GitHub's [privacy statement](https://docs.github.com/site-policy/privacy-policies/github-general-privacy-statement) applies.
- **Downloads** happen only when you click the update banner: the installer comes from this repository's releases
  and is checked (size and the SHA-256 published by GitHub) before it runs.
- **Turn it off** with right-click → **Check for updates**. *Ko-fi* and *GitHub* in the menu open your browser
  only when you click them.

## Build from source

Tally is a single Python file using only the standard library (tkinter included).

```powershell
python src/tally.py            # the widget, on your real data
python src/tally.py --demo     # sample data, reads and writes nothing
```

```powershell
python tests/test_ledger.py
python tools/check_translations.py
```

To build the app and the installer you need [Inno Setup 6](https://jrsoftware.org/isinfo.php):

```powershell
python -m pip install -r requirements-build.txt
winget install JRSoftware.InnoSetup
.\installer\build.ps1 -Version 1.0.0
```

This creates `publish\installer\Tally-Setup-1.0.0-x64.exe`.

<details>
<summary><b>Project layout</b></summary>

```
src/tally.py      the whole app: pricing, history, widget, hook setup, updates
src/lang/         one JSON file per language
src/assets/       app icon
tests/            history checks on synthetic transcripts
tools/            translation check, screenshot generator
design/logo/      logo and icons (generated by build.py)
docs/             website (GitHub Pages) and README images
installer/        Inno Setup script and build script
```

</details>

## Releasing

1. On GitHub, [draft a new release](https://github.com/Yurcek/Tally/releases/new) with a tag named `vX.Y.Z` and
   publish it.
2. The [Release workflow](.github/workflows/release.yml) runs the checks, builds the installer and attaches it as
   `Tally-Setup-X.Y.Z-x64.exe` (about 5 minutes). Installed copies offer the update on their next check.

Drafts and pre-releases are ignored by the in-app check. When prices change, update `PRICES` in `src/tally.py`
and release: the new rates apply from then on.

## Support Tally

Tally is free, open source and ad-free. If it helps you decide on your plan, you can
[buy me a coffee on Ko-fi](https://ko-fi.com/yurcek) ☕. It's entirely optional, and a star on GitHub helps too.

## Contributing

Bug reports and pull requests are welcome. Translations are the easiest way to help: see
[TRANSLATING.md](TRANSLATING.md). When you report a wrong number, please don't attach transcripts: they can
contain your code and prompts.

## License

[MIT](LICENSE). Tally is an independent project, not affiliated with or endorsed by Anthropic.
Claude and Claude Code are trademarks of Anthropic, PBC.
