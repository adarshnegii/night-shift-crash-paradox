# Local positive-only Sonar ref receiver

**What changed:** the published P3 evaluator answers *“was the quality gate positive?”*. Its exit 0 means quality REVIEW, not permission to update a branch: a draft PR can have REVIEW and an explicitly failed proposed status. This companion refuses the actual update to a disposable local bare Git server unless both quality and current eligibility are positive. It never submits a GitHub status or merges a PR.

## Reproduce (no account, network, inference, or installation)

From this folder run:

    sha256sum -c SHA256SUMS
    python3 -IB test_private_receiver.py -v

Python 3.11+, Git, Linux (Python at /usr/bin/python3 for the actual hook). Tests create a temporary bare repo, seed it, then exercise seven real local pushes. The sponsor API fixtures in this test are **synthetic**, evaluated by the original policy: draft REVIEW, neutral, superseded success, outage → four refusals with an unchanged ref; explicit clean positive → the pinned fast-forward succeeds; a different commit with identical bytes/tree is refused; the shipped production-mode hook also refuses the wrong update before network access. Other controls cover skipped/failed/missing/ignored checks, blocked PRs, stale dates and multiple refs. No worker code is executed. No evidence of a production GitHub veto or a live positive push is claimed.

## Trust boundary

The administrator, not the candidate, supplies an external policy file consisting of `pr`, `base`, and `head` (exact Git SHAs). The receiver accepts **only** a single update to `refs/heads/main` whose old and new OIDs match these pins and are commits in a fast-forward relation. The object actually installed must be the analyzed *head*, not a merge/squash/rebase commit. Git checks the old ref when updating, independently of the external service read. The Git directory, hooks, evaluator, configuration and Git binary must be controlled by an independent administrator; a user with direct write access to refs or the server is outside this test.

The production-mode hook executes only its evaluator from the administrator-owned hook directory. The helper loads the exact SHA-256-pinned public P3 code, which obtains two fresh anonymous read-only corroborations from GitHub and SonarCloud. A local allow requires source app 12526, explicit success, same base/head, non-draft, clean mergeable state, up-to-date branch, no external blockers and a ≤30-second observation. A positive quality-only result, network outage or unsupported object fails closed. Nothing accepts candidate-supplied JSON as sponsor proof; the test-only reader is not used by the shipped hook.

[Original public P3 evidence](https://github.com/adarshnegii/night-shift-crash-paradox/tree/a19a7364580dd8265a1b8ea416ffb53d87a6da9e/docs/judges/strict-sonar-prototype), including original 28 policy tests and historic PR #4 observation. The copied evaluator is byte-identical (`dc46ae44a4e3fe059630d3c00035d1eddeed8d28a84ea21812f1cb447ce13e10`).

## Deployment boundary

This is a tested, disposable **fast-forward-only Git server** reference, not a GitHub-hosted pre-receive hook, a deployed status check or a replacement for existing review policies. GitHub.com deployment would require an independently operated check/merge-queue integration, a review of app permissions and protected test-merge SHA behavior, live veto tests on an authorized disposable repo, and separate owner approval. If prospective commit ≠ analyzed head, obtain a real positive result on that exact revision or keep HOLD. Never copy approval between revisions. A change at an external service after the last read cannot be excluded; the prototype makes no distributed atomicity guarantee. The caller must separately enforce any additional approval or policy not covered here. No production installation is included.

No credential material, authorization files, model allocations or source repairs are included.
