# moving-advice

How often does a published security advisory change the version it tells you to install?

Protocol, code, tests and aggregate results for the study *When the Fix Was Not the Fix: How Published Security Advisories Change Their Version Advice*, by Ahmad Bin Tahir.

- [PROTOCOL.md](PROTOCOL.md): definitions and hypotheses, committed before the npm histories were collected, with a log of every later change.
- `collect/history.py`: fetches every revision of each reviewed advisory from the public GitHub Advisory Database.
- `analysis/drift.py`: compares the first and current advice. `analysis/extra.py`: sorts and lists the cases.
- `results/`: the numbers in the paper. `extra_*.json` lists every case. `*_before_review.json` holds the results before a correction described in the protocol.
- [paper/moving-advice.pdf](paper/moving-advice.pdf): the preprint.

## Run it

You need Python 3.11 or later and an authenticated GitHub CLI (`gh`). Release dates come from the collectors in [patch-shelf-life](https://github.com/AhmadBinTahir/patch-shelf-life).

```sh
pip install -r requirements.txt
python -m pytest -q tests
curl -o npm.zip https://osv-vulnerabilities.storage.googleapis.com/npm/all.zip
python collect/history.py npm npm.zip hist_npm
python analysis/drift.py npm hist_npm npm_releases.json results/npm.json cases_npm.json
python analysis/extra.py npm cases_npm.json hist_npm npm_releases.json results/npm.json results/extra_npm.json
```

Advisories change every day, so a new download will give slightly different numbers.
