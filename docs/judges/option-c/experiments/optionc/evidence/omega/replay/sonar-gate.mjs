const GITHUB_API = "https://api.github.com";
const TIMEOUT_MS = 8000;

const HOLD = "HOLD";
const REVIEW = "REVIEW";

function hold(reason) {
  return { decision: HOLD, reason };
}

function passing({ sha, checkRunId, detailsUrl }) {
  return {
    decision: REVIEW,
    reason: "sonar check passed",
    matchedSha: sha,
    checkRunId,
    detailsUrl,
  };
}

function isRepositoryPart(value) {
  return typeof value === "string" && /^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$/.test(value);
}

function isLowercaseHex40(sha) {
  return typeof sha === "string" && /^[0-9a-f]{40}$/.test(sha);
}

function isPositiveSafeInteger(value) {
  return (
    typeof value === "number" &&
    Number.isInteger(value) &&
    !Number.isNaN(value) &&
    value > 0 &&
    value <= Number.MAX_SAFE_INTEGER
  );
}

function isSafeName(name) {
  return typeof name === "string" && name.length > 0 && name.length <= 1000;
}

function isHttpsUrl(value) {
  if (typeof value !== "string") return false;
  try {
    const url = new URL(value);
    return url.protocol === "https:" && !url.username && !url.password &&
      !url.port && ["sonarcloud.io", "sonarqube.us"].includes(url.hostname);
  } catch {
    return false;
  }
}

function decideSonarGate(checkRuns, sha, expectedAppId, expectedName) {
  if (!Array.isArray(checkRuns)) {
    return hold("check runs is not an array");
  }
  if (!isLowercaseHex40(sha)) {
    return hold("sha is not a lowercase 40-hex string");
  }
  if (!isPositiveSafeInteger(expectedAppId)) {
    return hold("expected app id is not a positive safe integer");
  }
  if (!isSafeName(expectedName)) {
    return hold("expected name is not a safe nonempty string");
  }

  const exactShaRuns = checkRuns.filter(
    (run) =>
      run &&
      typeof run === "object" &&
      run.head_sha === sha &&
      typeof run.app === "object" &&
      run.app !== null &&
      run.app.id === expectedAppId &&
      typeof run.name === "string" &&
      run.name === expectedName
  );

  if (exactShaRuns.length === 0) {
    return hold("no matching check run for sha/app/name");
  }

  if (exactShaRuns.some((run) => run.status !== "completed")) {
    return hold("a matching check is pending");
  }
  if (exactShaRuns.some((run) => !isPositiveSafeInteger(run.id) ||
      !Number.isFinite(Date.parse(run.started_at))) ||
      new Set(exactShaRuns.map((run) => run.id)).size !== exactShaRuns.length) {
    return hold("ambiguous matching check metadata");
  }
  const newest = [...exactShaRuns].sort(
    (a,b) => (Date.parse(b.started_at) - Date.parse(a.started_at)) || b.id - a.id
  )[0];
  if (newest.conclusion !== "success") return hold("latest check did not succeed");
  if (!isHttpsUrl(newest.details_url)) return hold("invalid Sonar details link");

  return passing({
    sha: newest.head_sha,
    checkRunId: newest.id,
    detailsUrl: newest.details_url,
  });
}

async function fetchSonarGate({
  owner,
  repo,
  sha,
  expectedAppId,
  expectedName,
  fetchImpl = fetch,
}) {
  if (!isRepositoryPart(owner)) {
    return hold("owner is invalid");
  }
  if (!isRepositoryPart(repo)) {
    return hold("repo is invalid");
  }
  if (!isLowercaseHex40(sha)) {
    return hold("sha is not a lowercase 40-hex string");
  }
  if (!isPositiveSafeInteger(expectedAppId)) {
    return hold("expected app id is not a positive safe integer");
  }
  if (!isSafeName(expectedName)) {
    return hold("expected name is not a safe nonempty string");
  }

  const url = `${GITHUB_API}/repos/${encodeURIComponent(owner)}/${encodeURIComponent(repo)}/commits/${encodeURIComponent(sha)}/check-runs?per_page=100&filter=all`;

  let response;
  try {
    response = await fetchImpl(url, {
      method: "GET",
      headers: {
        Accept: "application/vnd.github+json",
        "User-Agent": "sonar-gate",
      },
      redirect: "error",
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
  } catch (error) {
    return hold(`network error: ${error instanceof Error ? error.message : String(error)}`);
  }

  if (!response.ok) {
    return hold(`HTTP ${response.status}: ${response.statusText}`);
  }

  let body;
  try {
    body = await response.json();
  } catch (error) {
    return hold(`malformed JSON: ${error instanceof Error ? error.message : String(error)}`);
  }

  if (
    !body ||
    typeof body !== "object" ||
    Array.isArray(body) ||
    !Number.isSafeInteger(body.total_count) ||
    !Array.isArray(body.check_runs)
  ) {
    return hold("malformed check-runs response");
  }

  const { total_count: totalCount, check_runs: checkRuns } = body;

  if (totalCount !== checkRuns.length) {
    return hold("pagination ambiguity: total count exceeds returned records");
  }

  return decideSonarGate(checkRuns, sha, expectedAppId, expectedName);
}

export { decideSonarGate, fetchSonarGate, HOLD, REVIEW };
