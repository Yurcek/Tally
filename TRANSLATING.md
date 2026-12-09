# Translating Tally

Tally speaks English, Italiano, Français, Español, Deutsch, 简体中文, 日本語 and Русский.
Every translation can be improved, and new languages are welcome. You don't need to know Python.

## Report a mistake (two minutes)

Open a **[translation issue](https://github.com/Yurcek/Tally/issues/new?template=translation.yml)**, pick the
language, paste the wrong text and write what it should say. A screenshot helps but isn't required.

## Fix it yourself

All the text lives in one JSON file per language:

```
src/lang/
  en.json       ← English, the reference
  it.json  fr.json  es.json  de.json  zh-Hans.json  ja.json  ru.json
```

1. Open your language's file on GitHub and click the ✏️ **Edit** button. GitHub forks the repository for you.
2. Change the text on the right of the colon. **Never change the key** on the left.
3. Click **Commit changes → Propose changes** and open the pull request.

### Rules for strings

| You see | What it means |
| --- | --- |
| `{plan}`, `{price}`, `{date}`… | Replaced by a value. Keep every one; you can move it within the sentence. |
| `×`, `·`, `→`, `⚠`, `↑`, `☕` | Symbols used in the widget. Keep them. |
| Keys starting with `_` | Notes, ignored by the app. |

Keep the tone short and plain, like Windows itself. Text marked `widget.*` sits in a narrow window: aim for
about the length of the English. Product names (Tally, Claude, Claude Code, Opus, Sonnet, Fable, Ko-fi, GitHub,
API, Windows) are not translated. Prices stay in US dollars, because that's how the API is billed.

A missing string isn't an error: the app shows the English text for it, so partial translations are fine.

## Add a language

1. Copy `src/lang/en.json` to `src/lang/<code>.json`, where `<code>` is the language code (`pt`, `ko`, `pl`…).
2. Translate the values and set `_language` to the language's own name (e.g. `Português`).
3. Add it to `LANGUAGES` in `src/tally.py` and, if Inno Setup has a messages file for it, to
   `[Languages]` and `[CustomMessages]` in `installer/Tally.iss`.

## Check your file

```powershell
python tools/check_translations.py
```

It flags invalid JSON, unknown keys and placeholders that differ from English. The same check runs on every pull
request.

## See it in the app

```powershell
python src/tally.py --demo
```

Then right-click the widget → **Language**. `--demo` shows sample numbers and doesn't read your data.
