"""GitHub API client wrapping PyGithub plus raw HTTP for diffs and reviews."""
from __future__ import annotations

import logging
from typing import Any

import requests
from github import Github, GithubException

logger = logging.getLogger("codereview.github")


class GitHubClient:
    def __init__(self, token: str) -> None:
        if not token:
            raise ValueError("GitHub token is required")
        self.token = token
        self.gh = Github(token)
        self._session = requests.Session()
        self._session.headers.update({
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "CodeReview-AI-Agent",
        })

    # ------------------------------------------------------------------
    # Metadata
    # ------------------------------------------------------------------
    def get_pr_metadata(self, repo_name: str, pr_number: int) -> dict[str, Any]:
        pr = self.gh.get_repo(repo_name).get_pull(pr_number)
        return {
            "title": pr.title,
            "body": pr.body or "",
            "html_url": pr.html_url,
            "base_sha": pr.base.sha,
            "head_sha": pr.head.sha,
            "author": pr.user.login,
            "state": pr.state,
        }

    # ------------------------------------------------------------------
    # Diff + files
    # ------------------------------------------------------------------
    def get_pr_diff(self, repo_name: str, pr_number: int) -> str:
        url = f"https://api.github.com/repos/{repo_name}/pulls/{pr_number}"
        headers = {"Accept": "application/vnd.github.v3.diff"}
        resp = self._session.get(url, headers=headers, timeout=30)
        resp.raise_for_status()
        return resp.text

    def get_pr_files(self, repo_name: str, pr_number: int) -> list[dict[str, Any]]:
        pr = self.gh.get_repo(repo_name).get_pull(pr_number)
        result: list[dict[str, Any]] = []
        for f in pr.get_files():
            result.append({
                "filename": f.filename,
                "status": f.status,
                "additions": f.additions,
                "deletions": f.deletions,
                "changes": f.changes,
                "patch": f.patch or "",
                "sha": f.sha,
            })
        return result

    def get_file_content(self, repo_name: str, path: str, ref: str | None = None) -> str:
        try:
            repo = self.gh.get_repo(repo_name)
            content = repo.get_contents(path, ref=ref) if ref else repo.get_contents(path)
            if isinstance(content, list):
                return ""
            return content.decoded_content.decode("utf-8", errors="replace")
        except GithubException as exc:
            logger.warning("Could not fetch %s@%s: %s", path, ref, exc)
            return ""

    # ------------------------------------------------------------------
    # Repo context
    # ------------------------------------------------------------------
    def get_repo_context(self, repo_name: str) -> dict[str, Any]:
        repo = self.gh.get_repo(repo_name)
        readme = ""
        try:
            readme_file = repo.get_readme()
            readme = readme_file.decoded_content.decode("utf-8", errors="replace")
        except GithubException:
            readme = ""
        return {
            "description": repo.description or "",
            "language": repo.language or "",
            "topics": repo.get_topics(),
            "readme": readme[:8000],  # cap
            "default_branch": repo.default_branch,
        }

    # ------------------------------------------------------------------
    # Posting comments / reviews
    # ------------------------------------------------------------------
    def post_pr_comment(self, repo_name: str, pr_number: int, body: str) -> None:
        issue = self.gh.get_repo(repo_name).get_issue(pr_number)
        issue.create_comment(body)

    def post_inline_comment(
        self,
        repo_name: str,
        pr_number: int,
        commit_sha: str,
        path: str,
        line: int,
        body: str,
    ) -> None:
        # Submit a one-comment review
        self.create_review(
            repo_name=repo_name,
            pr_number=pr_number,
            commit_sha=commit_sha,
            comments=[{"path": path, "line": line, "body": body}],
            body="",
            event="COMMENT",
        )

    def create_review(
        self,
        repo_name: str,
        pr_number: int,
        commit_sha: str,
        comments: list[dict[str, Any]],
        body: str,
        event: str = "COMMENT",
    ) -> None:
        url = f"https://api.github.com/repos/{repo_name}/pulls/{pr_number}/reviews"
        payload = {
            "commit_id": commit_sha,
            "body": body,
            "event": event,
            "comments": [
                {
                    "path": c["path"],
                    "line": int(c["line"]),
                    "side": c.get("side", "RIGHT"),
                    "body": c["body"],
                }
                for c in comments
                if c.get("path") and c.get("line")
            ],
        }
        resp = self._session.post(url, json=payload, timeout=30)
        if resp.status_code >= 300:
            # Fall back: post a plain issue comment so the review still surfaces
            logger.warning("create_review failed (%s): %s — falling back to issue comment", resp.status_code, resp.text[:300])
            self.post_pr_comment(repo_name, pr_number, body)
            return
        logger.info("Posted review %s on %s#%s", event, repo_name, pr_number)
