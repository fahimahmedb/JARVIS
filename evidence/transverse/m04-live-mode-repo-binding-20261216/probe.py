#!/usr/bin/env python3
"""Source-derived fragment probe for M04 LIVE repository binding; no network."""
REPOSITORY = "fahimahmedb/JARVIS"
COMMIT = "a" * 40

class Refusal(Exception):
    pass

class SyntheticGhReadOnlyGet:
    # Mirrors GhReadOnlyGet storing a repo and prefix-checking every endpoint.
    def __init__(self, repo):
        self._repo = repo
    def __call__(self, endpoint):
        prefix = "repos/" + self._repo + "/git/"
        if not isinstance(endpoint, str) or not endpoint.startswith(prefix):
            raise Refusal("GH_ENDPOINT_NOT_GRANTED")
        return {"ref":"refs/heads/main","object":{"type":"commit","sha":COMMIT}}

class SyntheticGitHubDocumentReader:
    # Mirrors GitHubDocumentReader storing repo/project/transport and using repo.
    def __init__(self, repo, project, get_json):
        self.repo, self.project, self._get = repo, project, get_json
    def head(self):
        ref = self._get("repos/" + self.repo + "/git/ref/heads/main")
        return ref["object"]["sha"]
    def read_document(self, grant, path):
        if grant.project != self.project or path not in dict(grant.sources):
            raise Refusal("GITHUB_DOCUMENT_SCOPE")
        return {"source_repo":self.repo,"path":path}

class Grant:
    project = "JARVIS"
    commit = COMMIT
    sources = (("docs/etat.md","b" * 40),)

def candidate_live_guard(reader, grant):
    if (not isinstance(reader, SyntheticGitHubDocumentReader)
        or not isinstance(getattr(reader, "_get", None), SyntheticGhReadOnlyGet)):
        raise Refusal("OWNER_LIVE_TRANSPORT_REQUIRED")
    if reader.head() != grant.commit:
        raise Refusal("CANONICAL_HEAD_DRIFT")
    return {
        "project":grant.project,
        "remote_freshness":"PINNED_MAIN_MATCHED_AT_TRANSPORT_CHECKS_ONLY",
        "source_repo":reader.read_document(grant,"docs/etat.md")["source_repo"]
    }

def corrected_live_guard(reader, grant):
    if (not isinstance(reader, SyntheticGitHubDocumentReader)
        or not isinstance(getattr(reader, "_get", None), SyntheticGhReadOnlyGet)
        or reader.repo != REPOSITORY
        or reader.project != grant.project
        or getattr(reader._get, "_repo", None) != REPOSITORY):
        raise Refusal("OWNER_LIVE_TRANSPORT_SCOPE_REQUIRED")
    if reader.head() != grant.commit:
        raise Refusal("CANONICAL_HEAD_DRIFT")
    return {
        "project":grant.project,
        "remote_freshness":"PINNED_MAIN_MATCHED_AT_TRANSPORT_CHECKS_ONLY",
        "source_repo":reader.read_document(grant,"docs/etat.md")["source_repo"]
    }

canonical = SyntheticGitHubDocumentReader(
    REPOSITORY, "JARVIS", SyntheticGhReadOnlyGet(REPOSITORY))
fork_repo = "fahimahmedb/JARVIS-fork"
fork = SyntheticGitHubDocumentReader(
    fork_repo, "JARVIS", SyntheticGhReadOnlyGet(fork_repo))

checks = {
    "canonical_candidate_passes": candidate_live_guard(canonical, Grant())["source_repo"] == REPOSITORY,
    "fork_candidate_guard_passes": candidate_live_guard(fork, Grant())["source_repo"] == fork_repo,
    "canonical_corrected_guard_passes": corrected_live_guard(canonical, Grant())["source_repo"] == REPOSITORY,
}
try:
    corrected_live_guard(fork, Grant())
    checks["fork_corrected_guard_rejects"] = False
except Refusal as exc:
    checks["fork_corrected_guard_rejects"] = str(exc) == "OWNER_LIVE_TRANSPORT_SCOPE_REQUIRED"

assert all(checks.values()), checks
print("M04_LIVE_MODE_REPO_BINDING_FRAGMENT=PASS")
for key, value in checks.items():
    print(f"{key}={value}")
print("CASES=4/4")
print("NETWORK_TOKEN_ORACLE_QUANT_RUNTIME=NOT_EXERCISED")
print("M04_LIVE_CLI_PATH=NOT_EXERCISED")
