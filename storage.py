"""Optional GitHub Private Repo storage backend for persistent cloud deployments."""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path

import requests


class GitHubStorage:
    """Syncs uploaded label images and index JSON to a private GitHub repository."""

    def __init__(self) -> None:
        self.token = os.getenv("GITHUB_TOKEN", "").strip()
        self.repo = os.getenv("GITHUB_STORAGE_REPO", "").strip()  # e.g. "username/shopee-labels-data"
        self.branch = os.getenv("GITHUB_STORAGE_BRANCH", "main").strip() or "main"
        self.enabled = bool(self.token and self.repo)

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    def _api_url(self, remote_path: str) -> str:
        clean = remote_path.lstrip("/")
        return f"https://api.github.com/repos/{self.repo}/contents/{clean}"

    def _get_sha(self, remote_path: str) -> str | None:
        resp = requests.get(
            self._api_url(remote_path),
            headers=self._headers(),
            params={"ref": self.branch},
            timeout=15,
        )
        if resp.status_code == 200:
            return resp.json().get("sha")
        return None

    def upload_bytes(self, remote_path: str, content: bytes, message: str) -> bool:
        """Create or update a file in the GitHub storage repo."""
        if not self.enabled:
            return False
        sha = self._get_sha(remote_path)
        payload = {
            "message": message,
            "content": base64.b64encode(content).decode("ascii"),
            "branch": self.branch,
        }
        if sha:
            payload["sha"] = sha
        resp = requests.put(
            self._api_url(remote_path),
            headers=self._headers(),
            json=payload,
            timeout=30,
        )
        return resp.status_code in (200, 201)

    def download_bytes(self, remote_path: str) -> bytes | None:
        """Download a file from the GitHub storage repo."""
        if not self.enabled:
            return None
        resp = requests.get(
            self._api_url(remote_path),
            headers=self._headers(),
            params={"ref": self.branch},
            timeout=20,
        )
        if resp.status_code != 200:
            return None
        data = resp.json()
        if "content" in data and data.get("encoding") == "base64":
            return base64.b64decode(data["content"])
        dl_url = data.get("download_url")
        if dl_url:
            r2 = requests.get(dl_url, headers=self._headers(), timeout=30)
            if r2.status_code == 200:
                return r2.content
        return None

    def sync_index_up(self, cache_path: Path) -> bool:
        if not self.enabled or not cache_path.exists():
            return False
        return self.upload_bytes(
            "shopee_labels_index.json",
            cache_path.read_bytes(),
            "Update Shopee labels index",
        )

    def sync_index_down(self, cache_path: Path) -> bool:
        if not self.enabled:
            return False
        raw = self.download_bytes("shopee_labels_index.json")
        if not raw:
            return False
        try:
            json.loads(raw.decode("utf-8"))
        except Exception:
            return False
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_bytes(raw)
        return True
