"""Measure how the version advice of a published advisory changes afterwards.

usage: drift.py {PyPI|npm} HISTORY_DIR RELEASES_JSON OUT_JSON [CASES_JSON]
The first public revision is compared with the current one, so changes that were later reverted do not count.
"""
import json, sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np

from core import intervals

END, WINDOW = "2026-12-29T00:00:00Z", 180
START = "2022-03-01"  # the public repository was filled with older advisories in February 2022
B = 2000


def when(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def view(record, eco, norm, parse):
    out = defaultdict(list)
    for a in record.get("affected", []):
        if a["package"]["ecosystem"] == eco:
            # in March 2023 the database briefly wrote an empty "fixed" value where no fix was known
            ranges = [{**r, "events": [e for e in r["events"] if e.get("fixed") != ""]} for r in a.get("ranges", [])]
            out[norm(a["package"]["name"])] += intervals(ranges, a.get("versions", []), parse)
    return dict(out)


def covered(v, iv):
    return any(v >= lo and (k == "open" or (v < hi if k == "fixed" else v <= hi)) for lo, hi, k in iv)


def fixes(iv):
    """Versions the advice tells people to install: range ends that no other range covers."""
    return {hi for _, hi, k in iv if k == "fixed" and not covered(hi, iv)}


def compare(revs, eco, norm, parse, releases):
    """revs: [{date, record}], oldest first. Returns one row per package named in the first revision."""
    V = [(when(r["date"]), view(r["record"], eco, norm, parse)) for r in revs]
    t0, first = V[0]
    last = V[-1][1]
    rows = []
    for p, iv in first.items():
        end = last.get(p, [])
        old = fixes(iv)
        bad = {v for v in old if covered(v, end)}

        def since(test):
            """Date from which the final state held without interruption."""
            t = None
            for d, v in V:
                if test(v.get(p, [])):
                    t = t or d
                else:
                    t = None
            return t
        rel = [v for v, d in releases.get(p, ()) if d <= t0]
        out = [d for v, d in releases.get(p, ()) if v in fixes(end)]
        stable = [v for v in rel if not v.is_prerelease]
        inside0, inside1 = {v for v in rel if covered(v, iv)}, {v for v in rel if covered(v, end)}
        t_bad = since(lambda x: any(covered(v, x) for v in bad)) if bad else None
        t_fix = since(lambda x: bool(fixes(x))) if not old and fixes(end) else None
        rows.append({"package": p, "first": str(t0), "had_fix": bool(old), "unsafe_fix": bool(bad),
                     "unsafe_after_days": (t_bad - t0).total_seconds() / 86400 if t_bad else None,
                     "fix_added_later": bool(not old and fixes(end)),
                     "fix_added_after_days": (t_fix - t0).total_seconds() / 86400 if t_fix else None,
                     # days the advisory kept saying "no fix" although the fix could be installed
                     "stale_no_fix_days": max(0, (t_fix - max(t0, min(out))).total_seconds() / 86400) if t_fix and out else None,
                     "fix_existed_at_start": bool(t_fix and out and min(out) <= t0),
                     "range_changed": sorted(iv, key=str) != sorted(end, key=str),
                     "releases_added": len(inside1 - inside0), "releases_removed": len(inside0 - inside1),
                     "stable_removed": sum(not v.is_prerelease for v in inside0 - inside1),
                     # no fix named, although the newest stable release was already outside the affected range
                     "newer_unaffected": bool(not old and stable and max(stable) not in inside0),
                     "releases": len(rel), "old_fix": sorted(map(str, bad)), "new_fix": sorted(map(str, fixes(end)))})
    return rows


def load(eco, folder, rel_path):
    from packaging.utils import canonicalize_name
    from packaging.version import Version
    from npmver import NpmVersion
    parse, norm = (Version, canonicalize_name) if eco == "PyPI" else (NpmVersion, str)
    rel = {}
    for p, d in json.load(open(rel_path, encoding="utf8")).items():
        rel[p] = []
        for v, (t, gone) in (d.items() if isinstance(d, dict) else ()):
            try:
                rel[p].append((parse(v), when(t if t[-1] == "Z" or "+" in t else t + "Z")))
            except ValueError:
                pass
    rows, flow = [], Counter()
    for f in sorted(Path(folder).glob("*.json")):
        every = json.loads(f.read_text(encoding="utf8"))
        H = [h for h in every if h["record"]]
        flow["advisories"] += 1
        flow["revisions that are not valid JSON"] += sum("invalid" in h for h in every)
        if every and "invalid" in every[0]:
            flow["first revision is not valid JSON"] += 1
        elif not H:
            flow["no readable revision"] += 1
        elif H[0]["date"] < START:
            flow["first seen before March 2022"] += 1
        elif H[-1]["record"].get("withdrawn"):
            flow["withdrawn later"] += 1
        else:
            try:
                new = compare(H, eco, norm, parse, rel)
            except ValueError:
                flow["version cannot be read"] += 1
                continue
            flow["analysed advisories"] += 1
            last = H[-1]["record"]
            for r in new:
                r.update(id=f.stem, revisions=len(H), severity=(last.get("database_specific") or {}).get("severity"))
            rows += new
    return rows, dict(flow)


def rate(rows, key, cond=lambda r: True, seed=1):
    """Share of advisory-package pairs with a 95% interval from resampling whole packages."""
    R = [r for r in rows if cond(r)]
    if not R:
        return None
    names = {p: i for i, p in enumerate(sorted({r["package"] for r in R}))}
    g, x = np.array([names[r["package"]] for r in R]), np.array([bool(r[key]) for r in R], float)
    n, s = np.bincount(g), np.bincount(g, x)
    rng = np.random.default_rng(seed)
    bs = [s @ m / (n @ m) for m in (np.bincount(rng.integers(0, len(n), len(n)), minlength=len(n)) for _ in range(B))]
    return {"n": len(R), "k": int(x.sum()), "est": round(float(x.mean()), 5), "ci": [round(float(v), 5) for v in np.percentile(bs, [2.5, 97.5])]}


def timing(R, key, seed=1):
    """Median days and share over 30 days, with intervals from resampling whole packages."""
    if not R:
        return None
    by = defaultdict(list)
    for r in R:
        by[r["package"]].append(r[key])
    groups, rng = list(by.values()), np.random.default_rng(seed)
    x = np.array([r[key] for r in R])
    med, over = [], []
    for _ in range(B):
        y = np.concatenate([groups[i] for i in rng.integers(0, len(groups), len(groups))])
        med.append(np.median(y)), over.append(np.mean(y > 30))
    e = lambda v, bs: {"est": round(float(v), 4), "ci": [round(float(z), 4) for z in np.percentile(bs, [2.5, 97.5])]}
    return {"n": len(R), "packages": len(groups), "median": e(np.median(x), med), "over_30": e(np.mean(x > 30), over)}


def summary(rows):
    fix, none = (lambda r: r["had_fix"]), (lambda r: not r["had_fix"])
    q = lambda k: timing([r for r in rows if r[k] is not None], k)
    for r in rows:
        r["unsafe_in_window"] = r["unsafe_after_days"] is not None and r["unsafe_after_days"] <= WINDOW
        r["watched"] = (when(END) - when(r["first"])).days >= WINDOW
        r["added"], r["removed"] = r["releases_added"] > 0, r["releases_removed"] > 0
    return {"pairs": len(rows), "packages": len({r["package"] for r in rows}), "range_changed": rate(rows, "range_changed"),
            "unsafe_fix": rate(rows, "unsafe_fix", fix), "fix_added_later": rate(rows, "fix_added_later", none),
            "releases_added": rate(rows, "added", lambda r: r["releases"]), "releases_removed": rate(rows, "removed", lambda r: r["releases"]),
            "days_to_unsafe_correction": q("unsafe_after_days"), "days_to_fix_added": q("fix_added_after_days"),
            "stale_no_fix_days": q("stale_no_fix_days"),
            "unsafe_within_180_days": rate(rows, "unsafe_in_window", lambda r: r["had_fix"] and r["watched"]),
            "no_fix_but_newest_unaffected": rate(rows, "newer_unaffected", none),
            "fix_existed_at_start": sum(r["fix_existed_at_start"] for r in rows)}


if __name__ == "__main__":
    rows, flow = load(*sys.argv[1:4])
    R = {"flow": flow, "main": summary(rows), "by_first_year": {y: summary(Y) for y in range(2022, 2027) if (Y := [r for r in rows if r["first"][:4] == str(y)])}}
    json.dump(R, open(sys.argv[4], "w", newline="\n"), indent=1)
    if len(sys.argv) > 5:
        json.dump([r for r in rows if r["unsafe_fix"] or r["fix_added_later"] or r["added"]], open(sys.argv[5], "w"), indent=0)
    print(json.dumps({"flow": flow, **R["main"]}, indent=0))
