"""Fetch every published revision of reviewed advisories from the github/advisory-database repository.

usage: history.py {PyPI|npm} OSV_ZIP OUT_DIR [SAMPLE_SIZE]
Writes one JSON file per advisory: [{oid, date, message, record}, ...], oldest first. Safe to restart.
Needs an authenticated GitHub CLI (gh).
"""
import json, random, subprocess, sys, time, zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HEAD = 'query{repository(owner:"github",name:"advisory-database"){'


def gql(body, tries=5):
    for k in range(tries):
        r = subprocess.run(["gh", "api", "graphql", "--input", "-"], input=json.dumps({"query": HEAD + body + "}}"}),
                           capture_output=True, text=True, encoding="utf8")
        try:
            d = json.loads(r.stdout)
            if d.get("data") and d["data"].get("repository") and "errors" not in d:
                return d["data"]["repository"]
        except json.JSONDecodeError:
            pass
        time.sleep(60 if "rate limit" in (r.stdout + r.stderr).lower() else 3 * (k + 1))
    return None


def paths(zip_path, eco):
    out = {}
    with zipfile.ZipFile(zip_path) as z:
        for n in z.namelist():
            if n.startswith("GHSA"):
                r = json.loads(z.read(n))
                for a in r.get("affected", []):
                    src = (a.get("database_specific") or {}).get("source") or ""
                    if a["package"]["ecosystem"] == eco and "/blob/main/" in src:
                        out[r["id"]] = src.split("/blob/main/")[1]
                        break
    return out


def read(blob):
    """A few historical files are not valid JSON; keep their text and mark them instead of guessing."""
    text = (blob or {}).get("text")
    try:
        return {"record": json.loads(text) if text else None}
    except json.JSONDecodeError:
        return {"record": None, "invalid": text}


def batch(items, out):
    """items: up to 10 (id, path). First the commit lists, then the file at each commit."""
    q = "ref(qualifiedName:\"main\"){target{...on Commit{" + "".join(
        f'a{i}:history(first:100,path:"{p}"){{nodes{{oid committedDate messageHeadline}}}}' for i, (_, p) in enumerate(items)) + "}}}"
    d = gql(q)
    if not d:
        return len(items)
    revs = [(i, n) for i in range(len(items)) for n in reversed(d["ref"]["target"][f"a{i}"]["nodes"])]
    got = {}
    for s in range(0, len(revs), 30):
        part = revs[s:s + 30]
        b = gql("".join(f'b{k}:object(expression:"{n["oid"]}:{items[i][1]}"){{...on Blob{{text}}}}' for k, (i, n) in enumerate(part)))
        if b is None:
            return len(items)
        for k, (i, n) in enumerate(part):
            t = b[f"b{k}"]
            got.setdefault(i, []).append({"oid": n["oid"], "date": n["committedDate"], "message": n["messageHeadline"],
                                          **read(t)})
    for i, (g, _) in enumerate(items):
        (out / f"{g}.json").write_text(json.dumps(got.get(i, [])), encoding="utf8")
    return 0


if __name__ == "__main__":
    eco, zip_path, out = sys.argv[1], sys.argv[2], Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    P = sorted(paths(zip_path, eco).items())
    if len(sys.argv) > 4:
        P = random.Random(20261229).sample(P, int(sys.argv[4]))
    todo = [x for x in P if not (out / f"{x[0]}.json").exists()]
    print(len(P), "advisories,", len(todo), "to fetch", flush=True)
    failed, t = 0, time.time()
    with ThreadPoolExecutor(4) as ex:
        for k, f in enumerate(ex.map(lambda s: batch(todo[s:s + 10], out), range(0, len(todo), 10))):
            failed += f
            if k % 20 == 0:
                print(k * 10, "done", failed, "failed", round(time.time() - t), "s", flush=True)
    print("finished; failed", failed, flush=True)
