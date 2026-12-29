# Protocol: when a published security advisory changes its advice

Written and committed before any npm edit history was collected.

## Question
A security advisory tells people which versions are vulnerable and which version to install. Advisories are edited after publication. How often does the version advice change in a way that matters to somebody who already acted on it, and how long does the wrong or missing advice stay up?

## Data
Every public revision of each reviewed advisory in the `github/advisory-database` git repository, for all advisories in the OSV export of 2026-12-29. Release dates come from the package registries.

- PyPI is the **exploration** set. npm is the **confirmation** set.
- Advisories whose first public revision is before 2022-03-01 are excluded, because the repository was filled with older records in February 2022 and their original advice is unknown.
- Advisories withdrawn later, or with versions that cannot be parsed, are excluded and counted.

## Definitions
The unit is one advisory and one package named in its first public revision. The first revision is compared with the **current** one, so a change that was later reverted does not count.

- **Recommended fix:** a version that ends an affected range (`fixed`) and lies in no other affected range of the same revision.
- **Unsafe fix:** a version recommended in the first revision that the current revision lists as affected.
- **Fix added later:** the first revision named no fix and the current one does.
- **Stale "no fix":** days from the later of the first revision and the release of the fix, to the revision that first named a fix and kept naming one.
- **Releases added:** at least one release that existed at first publication was outside the affected ranges then and is inside them now.
- Dates of change are the start of the last uninterrupted period in which the current state held.

Intervals use 2,000 bootstrap samples of whole packages.

## Hypotheses for npm
- **H1.** At least 0.3% of advisories that named a fix named one that is now listed as affected.
- **H2.** More than half of those corrections came more than 30 days after publication.
- **H3.** At least 15% of advisories that first named no fix gained one later.
- **H4.** Among those, the "no fix" advice stayed up for a median of more than 7 days after the fix could be installed.
- **H5.** At least 1% of advisories now cover a release that they first presented as unaffected.

H1, H3 and H5 are **supported** if the 95% interval lies wholly above the threshold, **leaning** if only the estimate does, and **not supported** otherwise. H2 and H4 use a bootstrap interval over packages in the same way. All five are reported whatever the result.

## Checks fixed now
Every unsafe-fix case on npm is read by hand against the raw revisions, and cases that come from formatting rather than advice are reported separately. Results are also split by year of first publication.

## Known limits
The current revision is treated as correct, but it may still be wrong, so unsafe fixes are undercounted. Recent advisories have had less time to be corrected. A git revision shows when the public record changed, not when each tool picked up the change.

## Already seen
PyPI results from a partial collection are in `results/explore_pypi_partial.json`. The remaining PyPI histories will be added to the exploration set.

## Input files (SHA-256)
```
5ed1f05ff92258b0a37d94e3c036cb9fa260f7ada5d7ab6f927e52fca7c3145f  npm.zip
de5a2558069bffc297176433d811973a20b9b5b0a3922a76b6e5f8644439d85e  PyPI.zip
be9f83a4b33a73b020a35c493eee81b3e8d0cb579f1691cc1058df4525a68340  npm_releases.json
eae232117aac4555e430ec93fa11e20cfa9e49b86a9440f3617882f634e6d7aa  pypi_releases.json
```

## Change log
- **2026-12-29, collection stopped and restarted.** The npm collection crashed after 1,030 of 8,463 advisories on a historical revision that is not valid JSON. The collector now keeps such text and marks it, and an advisory whose first revision is invalid is excluded and counted.
- **2026-12-29, unplanned early look.** The npm analysis was run by mistake on those 1,030 advisories before the collection was complete (670 analysed; unsafe fixes 2 of 678, fixes added later 11 of 66, releases added 9 of 736). No hypothesis, definition or threshold was changed afterwards.
- PyPI results now come from the complete collection (`results/pypi.json`).
- **2026-12-29, crash fixed before any complete npm result.** Comparing a version with an open range end raised an error for npm versions. The comparison now returns "different". No definition changed.
- **2026-12-29, correction after review.** For some days in March 2023 the database wrote `"fixed": ""` where no fix was known. The code treated this as an unreadable version and dropped the whole advisory. Nearly all of these named no fix, the group that H3 and H4 measure. An empty value now means "no fix". Results before this change are kept in `results/*_before_review.json`. No outcome changed.
- **2026-12-29, additions after the results were known** (all exploratory): classes of unsafe fixes, cleared stable releases, a fixed 180-day follow-up window, and entries that name no fix although the newest release is unaffected.
- The words "first public revision" above mean the first revision of the reviewed advisory file. Earlier unreviewed records are stored under another path and were not collected.
