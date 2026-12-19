# Sonar success is necessary, not permission to merge

Crash Paradox checks the real SonarCloud result and GitHub check for a specific candidate. This exhibit demonstrates a **read-only prototype**, not an installed app, posted status, or deployed merge rule. It did not run a model and is separate from the qualifying overnight run and the later Omega recovery drill.

## Real observation

At 19:06:10 UTC on Dec 19 (00:36:10 IST on Dec 20), the verifier twice observed explicit Sonar success for [draft PR #4](https://github.com/adarshnegii/night-shift-crash-paradox/pull/4), head `93eec8959b138e0bf636b2d41e2de6e770d1052a`, via [GitHub check 155897612633](https://github.com/adarshnegii/night-shift-crash-paradox/runs/155897612633) from App 12526 and the [same-revision Sonar result](https://sonarcloud.io/dashboard?id=adarshnegii_night-shift-crash-paradox&pullRequest=4). The quality decision was **REVIEW**. The *proposed enforcement status* would still have been **failure** after pending: the PR was draft and its head was one commit ahead and two behind the actual protected base. Its PR-reported base differed from the live main ref. No status was posted and merging was not authorized. `observed-pr4.json` is a field-limited projection of that observation, not an API transcript or signature.

## Reproduce

Python 3.11 or newer; standard library only.

```sh
sha256sum -c SHA256SUMS
python3 -B -m unittest -v
python3 -B gate.py --pr 4 --sha 93eec8959b138e0bf636b2d41e2de6e770d1052a
```

The 28 tests are **synthetic** and offline. The last command reads current public GitHub/SonarCloud evidence, so a different time can produce HOLD. The optional `--github-readonly-gh` uses only GETs through your existing official GitHub CLI sign-in if anonymous GitHub reads are limited; SonarCloud remains public. Exit 0 indicates quality REVIEW, not permission to merge or even an advisory positive enforcement status. Exit 2 means HOLD. The CLI never writes GitHub statuses.

The gate rejects neutral, skipped, failed, ambiguous and missing check evidence; a later trusted nonpositive check overrides an earlier success. It checks the genuine sponsor's identity, the exact SHA and current protected base, Sonar's matching PR revision and five explicit quality conditions, and consistency across two bounded observations. It proposes success only for a current, non-draft candidate that also meets its local structural requirements. The originating candidate never controls the verifier or its authority.

## Deployment boundary

GitHub documents that [required Checks can accept neutral or skipped](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks). [Legacy commit statuses](https://docs.github.com/en/rest/commits/statuses) instead support only error, failure, pending and success. A proposed companion App, controlled outside candidate code, would post that strictly positive status with minimal permissions and a pinned source. It would neither relax the existing Sonar App pin nor create a bypass or auto-merge.

Before deployment, validate GitHub App source eligibility and permissions, exact head vs test-merge-commit behavior, race and supersession handling, and every enabled merge path in a disposable repository. No deployment or merge prevention is demonstrated here; a stale positive status could outlive a missed event, and two matching observations do not make GitHub and Sonar transactional. A genuine broker-level veto would require its own reviewed design and operational tests. See [ruleset guidance](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets).
