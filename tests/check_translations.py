"""Every dashboard text wrapped in t(...) must have a French translation with the same {placeholders}.

    python tests/check_translations.py        → exit 1 and the list of missing texts if any
"""

import json
import re
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "dashboard" / "frontend" / "src"
FILES = ["App.jsx", "Login.jsx", "Sidebar.jsx", "HistoryChart.jsx", "ui.jsx", "triggers.js"]
# Texts that reach t() through variables (levels, roles, menu names, setup steps, outcome labels, ...)
DYNAMIC = [
    "WATCH", "INTERVENE NOW", "SYSTEM OFFLINE", "NORMAL", "OK", "UNCERTAIN", "REJECTED", "Awaiting signal", "Connecting",
    "Electrician", "Guard", "Maintenance manager", "Plant manager", "admin", "viewer",
    "Red alarm lamp", "Orange alarm lamp", "Green run lamp", "Alarm red", "Alarm orange", "Run green", "On", "Off",
    "Oil temperature", "Winding temperature", "Pressure",
    "Overview", "Instrument Detail", "Alert Log", "Alert Detail", "Settings", "Morning Review", "Monthly Report", "Customers",
    "Your substation", "Alarm thresholds", "Who gets the alerts", "Box and alarm sound",
    "Watch", "Intervene now", "System offline", "Real problem, fixed", "Real problem, follow-up needed",
    "False alarm: camera or reading error", "False alarm: another sound", "Test or planned maintenance", "Nothing found",
    "COMING", "FALSE ALARM", "Simulator", "Live", "Recorded",
    "Wrong username or password.",
]


def first_argument(src, i):
    depth, j = 0, i
    while j < len(src):
        ch = src[j]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            if depth == 0:
                return src[i:j]
            depth -= 1
        elif ch == "," and depth == 0:
            return src[i:j]
        elif ch in "'\"`":
            j += 1
            while j < len(src) and src[j] != ch:
                j += 2 if src[j] == "\\" else 1
        j += 1
    return ""


def keys():
    found = []
    for path in [SRC / f for f in FILES] + sorted((SRC / "pages").glob("*.jsx")):
        src = path.read_text(encoding="utf-8")
        for m in re.finditer(r"(?<![\w.])t\(", src):
            for lit in re.finditer(r"'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\"", first_argument(src, m.end())):
                k = (lit.group(1) if lit.group(1) is not None else lit.group(2)).replace("\\'", "'").replace('\\"', '"')
                if re.search(r"[A-Za-z]", k) and k not in found:
                    found.append(k)
    return found + [k for k in DYNAMIC if k not in found]


def main():
    fr = json.loads((SRC / "i18n" / "fr.json").read_text(encoding="utf-8"))
    all_keys = keys()
    missing = [k for k in all_keys if k not in fr]
    placeholders = [k for k in all_keys if k in fr and
                    set(re.findall(r"\{\w+\}", k)) != set(re.findall(r"\{\w+\}", fr[k]))]
    print(f"{len(all_keys)} texts · {len(missing)} missing in fr.json · {len(placeholders)} placeholder mismatches")
    for k in missing:
        print("  MISSING:", k)
    for k in placeholders:
        print("  PLACEHOLDERS DIFFER:", k)
    return 1 if missing or placeholders else 0


if __name__ == "__main__":
    sys.exit(main())
