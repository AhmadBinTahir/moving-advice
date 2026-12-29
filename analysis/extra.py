"""Checks decided after seeing the results. Exploratory: they describe the cases, they do not confirm anything.

usage: extra.py {PyPI|npm} CASES_JSON HISTORY_DIR RELEASES_JSON SUMMARY_JSON OUT_JSON [DOWNLOADS_JSON]
"""
import json, sys
from collections import Counter
from pathlib import Path

from drift import rate

eco, cases, hist, rel_path, summary, out = sys.argv[1:7]
from packaging.utils import canonicalize_name
from packaging.version import Version
from npmver import NpmVersion
parse, norm = (Version, canonicalize_name) if eco == "PyPI" else (NpmVersion, str)
rel = json.load(open(rel_path, encoding="utf8"))
C = [r for r in json.load(open(cases)) if r["unsafe_fix"]]


def known(p):
    out = set()
    for v in rel.get(p) or {}:
        try:
            out.add(parse(v))
        except ValueError:
            pass
    return out


def kind(r):
    """Mechanical classes, checked in this order."""
    have = known(r["package"])
    old = [parse(v) for v in r["old_fix"]]
    if r["range_end_moved"] and not r["new_fix"]:
        return "fix removed, range still ends at the named version"
    if not any(v in have for v in old):
        return "named version is not in the registry"
    if all(v.is_prerelease for v in old):
        return "only a prerelease changed"
    return "installable version now listed as affected"


for r in C:
    H = [h for h in json.loads((Path(hist) / f"{r['id']}.json").read_text(encoding="utf8")) if h["record"]]
    a, b = H[0]["record"], H[-1]["record"]
    ends = [(x.get("database_specific") or {}).get("last_known_affected_version_range", "") for x in b["affected"] if norm(x["package"]["name"]) == r["package"]]
    r["range_end_moved"] = any(e == f"< {v}" for e in ends for v in r["old_fix"])
    r["kind"] = kind(r)
    r["text_changed"] = a.get("details") != b.get("details")
    r["reversed"] = r["kind"].startswith("installable") and r["stable_removed"] > 0
real = [r for r in C if r["kind"].startswith("installable")]
S = json.load(open(summary))["main"]["unsafe_fix"]
R = {"cases": len(C), "advisories": len({r["id"] for r in C}), "kinds": Counter(r["kind"] for r in C),
     "installable": len(real), "installable_advisories": len({r["id"] for r in real}), "installable_share": round(len(real) / S["n"], 5),
     "installable_within_1_day": sum(r["unsafe_after_days"] <= 1 for r in real), "installable_over_30_days": sum(r["unsafe_after_days"] > 30 for r in real),
     "installable_over_180_days": sum(r["unsafe_after_days"] > 180 for r in real), "high_or_critical": sum(r["severity"] in ("HIGH", "CRITICAL") for r in real),
     "no_fix_now": sum(not r["new_fix"] for r in real), "reversed": len([r for r in real if r["reversed"]]), "reversed_advisories": len({r["id"] for r in real if r["reversed"]}),
     "text_unchanged": sum(not r["text_changed"] for r in real)}
if len(sys.argv) > 7:
    dl = json.load(open(sys.argv[7]))
    R["over_1m_monthly_downloads"] = len({r["package"] for r in real if (dl.get(r["package"]) or 0) >= 1_000_000})
R["list"] = [{k: r[k] for k in ("id", "package", "severity", "kind", "old_fix", "new_fix", "reversed")} | {"first": r["first"][:10], "days": round(r["unsafe_after_days"], 1)} for r in C]
json.dump(R, open(out, "w", newline="\n"), indent=1)
print({k: v for k, v in R.items() if k != "list"})
for r in C:
    if not r["kind"].startswith("installable") or r["reversed"]: print(r["id"], r["package"], r["kind"], r["old_fix"], r["new_fix"], "REVERSED" if r["reversed"] else "")
