"""Checks every src/lang/*.json against en.json: valid JSON, no unknown keys, same {placeholders}.

    python tools/check_translations.py

Missing keys are listed but allowed (the app shows English for them); anything else fails.
"""
import json
import re
import sys
from pathlib import Path

LANG = Path(__file__).resolve().parents[1] / "src" / "lang"
PLACEHOLDER = re.compile(r"\{(\w+)\}")


def main():
    english = json.loads((LANG / "en.json").read_text(encoding="utf-8"))
    keys = {k for k in english if not k.startswith("_")}
    failed = False
    for path in sorted(LANG.glob("*.json")):
        try:
            strings = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            print(f"{path.name}: invalid JSON: {exc}")
            failed = True
            continue
        problems = [f"unknown key {k}" for k in strings if not k.startswith("_") and k not in keys]
        for key in keys & strings.keys():
            if set(PLACEHOLDER.findall(strings[key])) != set(PLACEHOLDER.findall(english[key])):
                problems.append(f"{key}: placeholders differ from English")
        missing = sorted(keys - strings.keys())
        failed |= bool(problems)
        status = "FAIL" if problems else "ok"
        print(f"{path.name}: {status}" + (f" ({len(missing)} missing, shown in English)" if missing else ""))
        for problem in problems:
            print("   ", problem)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
