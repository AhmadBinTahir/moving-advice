import sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "analysis"))
from packaging.version import Version as V
from drift import compare, timing


def rev(d, *events, name="p"):
    return {"date": f"2025-01-{d:02}T00:00:00Z", "record": {"affected": [{"package": {"name": name, "ecosystem": "PyPI"},
            "ranges": [{"type": "ECOSYSTEM", "events": list(e)}]} for e in events]}}


I, F, L = (lambda v: {"introduced": v}), (lambda v: {"fixed": v}), (lambda v: {"last_affected": v})
REL = {"p": [(V(v), datetime(2024, 1, 1, tzinfo=timezone.utc)) for v in ("1.0", "2.0", "2.1")]}
run = lambda *r: compare(r, "PyPI", str, V, REL)[0]


def test_corrected_fix_is_unsafe():
    r = run(rev(1, [I("0"), F("2.0")]), rev(11, [I("0"), F("2.1")]))
    assert r["unsafe_fix"] and r["unsafe_after_days"] == 10 and r["releases_added"] == 1 and r["new_fix"] == ["2.1"]


def test_reverted_change_does_not_count():
    a = [I("0"), F("2.0")]
    r = run(rev(1, a), rev(5, [I("0"), F("2.1")]), rev(6, a))
    assert not r["unsafe_fix"] and not r["range_changed"]


def test_date_is_the_lasting_change():
    a, b = [I("0"), F("2.0")], [I("0"), F("2.1")]
    assert run(rev(1, a), rev(3, b), rev(4, a), rev(9, b))["unsafe_after_days"] == 8


def test_fix_added_later():
    r = run(rev(1, [I("0"), L("2.0")]), rev(4, [I("0"), F("2.1")]))
    assert not r["had_fix"] and r["fix_added_later"] and r["fix_added_after_days"] == 3 and not r["unsafe_fix"]


def test_narrowed_range_and_removed_package():
    r = run(rev(1, [I("0"), F("2.1")]), rev(2, [I("2.0"), F("2.1")]))
    assert r["releases_removed"] == 1 and not r["unsafe_fix"]
    assert not run(rev(1, [I("0"), F("2.0")]), rev(2, [I("0")], name="q"))["unsafe_fix"]


def test_second_branch_fix():
    r = run(rev(1, [I("0"), F("1.0")], [I("2.0"), F("2.1")]), rev(2, [I("0"), F("1.1")], [I("2.0"), F("2.1")]))
    assert r["unsafe_fix"] and r["old_fix"] == ["1.0"]


def test_stale_no_fix_counts_from_release_of_the_fix():
    early = {"p": REL["p"] + [(V("2.2"), datetime(2025, 1, 3, tzinfo=timezone.utc))]}
    H = [rev(1, [I("0"), L("2.1")]), rev(9, [I("0"), F("2.2")])]
    r = compare(H, "PyPI", str, V, early)[0]
    assert r["stale_no_fix_days"] == 6 and not r["fix_existed_at_start"]
    assert run(rev(1, [I("0"), L("2.0")]), rev(4, [I("0"), F("2.1")]))["stale_no_fix_days"] == 3


def test_timing():
    r = timing([{"package": "a", "d": 10}, {"package": "a", "d": 40}, {"package": "b", "d": 50}], "d")
    assert r["median"]["est"] == 40 and r["over_30"]["est"] == .6667 and r["packages"] == 2


def test_invalid_json_is_kept_and_marked():
    sys.path.insert(0, str(Path(__file__).parent.parent / "collect"))
    from history import read
    assert read({"text": '{"a": 1}'}) == {"record": {"a": 1}} and read(None) == {"record": None}
    assert read({"text": '{"a": "\\x"}'})["record"] is None and "invalid" in read({"text": '{"a": "\\x"}'})


def test_open_range_can_be_compared_on_npm():
    from npmver import NpmVersion
    def npm(r):
        r["record"]["affected"][0]["package"]["ecosystem"] = "npm"
        return r
    r = compare([npm(rev(1, [I("0"), F("2.0.0")])), npm(rev(2, [I("0")]))], "npm", str, NpmVersion, {})[0]
    assert r["range_changed"] and r["unsafe_fix"]


def test_empty_fixed_means_no_fix():
    r = run(rev(1, [I("0"), L("2.0")]), rev(2, [I("0"), F("")]), rev(5, [I("0"), F("2.1")]))
    assert not r["had_fix"] and r["fix_added_later"] and r["fix_added_after_days"] == 4


def test_newest_release_outside_range_without_named_fix():
    assert run(rev(1, [I("0"), L("2.0")]))["newer_unaffected"] and not run(rev(1, [I("0")]))["newer_unaffected"]


def test_cleared_prereleases_are_not_stable():
    rel = {"p": REL["p"] + [(V("1.5.dev1"), datetime(2024, 1, 1, tzinfo=timezone.utc))]}
    r = compare([rev(1, [I("0"), F("2.0")]), rev(2, [I("0"), F("1.5.dev1")], [I("1.9"), F("2.1")])], "PyPI", str, V, rel)[0]
    assert r["releases_removed"] == 1 and r["stable_removed"] == 0
