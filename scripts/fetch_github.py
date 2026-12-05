#!/usr/bin/env python3
"""Fetch public GitHub profile, pinned or top repositories, and recent
public activity for PrafullJ0shi. Writes data/github.json and assets/avatar.jpg.

Uses the public GitHub API. A token is optional and is read only from the
GITHUB_TOKEN environment variable (set automatically on GitHub Actions).
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Calcutta")
ROOT = Path(__file__).resolve().parents[1]
OUT_PATH = ROOT / "data" / "github.json"
AVATAR_PATH = ROOT / "assets" / "avatar.jpg"
LOGIN = "PrafullJ0shi"
API = "https://api.github.com"
EMAIL_RE = re.compile(r"\b[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}\b", re.I)
FORBIDDEN = re.compile(r"uttaranchal|dehradun|shritej|shirude|arts\s*&\s*science|student\s*id", re.I)
# Keep descriptions short enough for one table line without cutting mid-word later in CSS.
MAX_DESC = 220


def token() -> str:
    return (os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or "").strip()


def headers() -> dict:
    h = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "hackathon-log-build",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    tok = token()
    if tok:
        h["Authorization"] = f"Bearer {tok}"
    return h


def get_json(url: str, data: bytes | None = None, method: str = "GET") -> object:
    req = urllib.request.Request(url, data=data, headers=headers(), method=method)
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        raise SystemExit(f"GitHub API {exc.code} for {url}: {body[:400]}") from exc
    return json.loads(raw.decode("utf-8"))


def clean(text: str | None) -> str:
    if not text:
        return ""
    s = EMAIL_RE.sub("", str(text))
    s = FORBIDDEN.sub("", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def one_line(text: str | None) -> str:
    s = clean(text)
    if len(s) <= MAX_DESC:
        return s
    cut = s[: MAX_DESC + 1]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(".,;:") + "…"


def parse_gh_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt.astimezone(IST)
    except ValueError:
        return None


def format_dt(dt: datetime | None) -> str:
    if dt is None:
        return ""
    if dt.hour == 0 and dt.minute == 0:
        return dt.strftime("%-d %b %Y")
    return dt.strftime("%-d %b %Y, %-I:%M %p IST")


def fetch_user() -> dict:
    return get_json(f"{API}/users/{LOGIN}")


def fetch_pinned() -> list[dict]:
    query = {
        "query": """
        query($login: String!) {
          user(login: $login) {
            pinnedItems(first: 6, types: REPOSITORY) {
              nodes {
                ... on Repository {
                  name
                  description
                  url
                  homepageUrl
                  primaryLanguage { name }
                  stargazerCount
                  forkCount
                  updatedAt
                  pushedAt
                  isPrivate
                  isFork
                }
              }
            }
          }
        }
        """,
        "variables": {"login": LOGIN},
    }
    body = json.dumps(query).encode("utf-8")
    req_headers = headers()
    req_headers["Content-Type"] = "application/json"
    req = urllib.request.Request(
        f"{API}/graphql", data=body, headers=req_headers, method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError:
        return []
    if payload.get("errors"):
        return []
    nodes = (
        payload.get("data", {})
        .get("user", {})
        .get("pinnedItems", {})
        .get("nodes")
        or []
    )
    out = []
    for n in nodes:
        if not n or n.get("isPrivate"):
            continue
        out.append(repo_record(n, source="pinned"))
    return out


def repo_record(n: dict, source: str) -> dict:
    lang = n.get("primaryLanguage")
    if isinstance(lang, dict):
        language = lang.get("name") or ""
    else:
        language = n.get("language") or ""
    updated = parse_gh_time(n.get("pushedAt") or n.get("updatedAt") or n.get("pushed_at") or n.get("updated_at"))
    url = n.get("url") or n.get("html_url") or ""
    return {
        "name": n.get("name") or "",
        "description": one_line(n.get("description")),
        "url": url,
        "language": language,
        "stars": int(n.get("stargazerCount") or n.get("stargazers_count") or 0),
        "updated": format_dt(updated),
        "updated_iso": updated.isoformat() if updated else "",
        "source": source,
    }


def fetch_top_repos() -> list[dict]:
    rows = get_json(f"{API}/users/{LOGIN}/repos?per_page=100&type=owner&sort=updated")
    if not isinstance(rows, list):
        return []
    public = [r for r in rows if not r.get("private") and not r.get("fork")]
    public.sort(key=lambda r: (-int(r.get("stargazers_count") or 0), r.get("pushed_at") or "", r.get("name") or ""))
    return [repo_record(r, source="top") for r in public[:6]]


def fetch_events() -> list[dict]:
    rows = get_json(f"{API}/users/{LOGIN}/events/public?per_page=100")
    if not isinstance(rows, list):
        return []
    wanted = {"PushEvent", "CreateEvent", "ReleaseEvent"}
    out: list[dict] = []
    for ev in rows:
        typ = ev.get("type") or ""
        if typ not in wanted:
            continue
        repo = (ev.get("repo") or {}).get("name") or ""
        repo_url = f"https://github.com/{repo}" if repo else ""
        when = parse_gh_time(ev.get("created_at"))
        payload = ev.get("payload") or {}
        action = ""
        detail = ""
        if typ == "PushEvent":
            size = int(payload.get("size") or payload.get("distinct_size") or 0)
            ref = payload.get("ref") or ""
            branch = ref.split("/")[-1] if ref else ""
            noun = "commit" if size == 1 else "commits"
            if size <= 0:
                size = len(payload.get("commits") or []) or 1
                noun = "commit" if size == 1 else "commits"
            action = "Pushed"
            detail = f"{size} {noun}" + (f" to {branch}" if branch else "")
        elif typ == "CreateEvent":
            ref_type = payload.get("ref_type") or ""
            ref = payload.get("ref") or ""
            if ref_type == "repository":
                action = "Created repository"
                detail = ""
            elif ref_type == "tag":
                action = "Created tag"
                detail = ref
            elif ref_type == "branch":
                # Skip ordinary branch creates; they add noise next to pushes.
                continue
            else:
                action = f"Created {ref_type}".strip()
                detail = ref
        elif typ == "ReleaseEvent":
            rel = payload.get("release") or {}
            tag = rel.get("tag_name") or payload.get("tag_name") or ""
            action = "Released"
            detail = tag
        out.append({
            "date": format_dt(when),
            "date_iso": when.isoformat() if when else "",
            "action": action,
            "detail": clean(detail),
            "repo": repo.split("/", 1)[-1] if repo else "",
            "repo_full": repo,
            "repo_url": repo_url,
        })
        if len(out) >= 40:
            break
    out.sort(key=lambda r: r.get("date_iso") or "", reverse=True)
    return out[:20]


def fetch_avatar(url: str) -> str:
    if not url:
        return ""
    # Prefer a modest size.
    sep = "&" if "?" in url else "?"
    fetch_url = f"{url}{sep}s=128"
    req = urllib.request.Request(fetch_url, headers={"User-Agent": "hackathon-log-build"})
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = resp.read()
            ctype = resp.headers.get("Content-Type", "image/jpeg")
    except urllib.error.URLError:
        return ""
    AVATAR_PATH.parent.mkdir(parents=True, exist_ok=True)
    AVATAR_PATH.write_bytes(data)
    return "assets/avatar.jpg"


def build() -> dict:
    user = fetch_user()
    pinned = fetch_pinned()
    repos = pinned or fetch_top_repos()
    origin = "pinned" if pinned else "top"
    activity = fetch_events()
    avatar_rel = fetch_avatar(user.get("avatar_url") or "")
    generated = datetime.now(IST)
    created = parse_gh_time(user.get("created_at"))
    payload = {
        "generated_at": generated.isoformat(),
        "generated_at_label": generated.strftime("%-d %b %Y, %-I:%M %p IST"),
        "timezone": "Asia/Calcutta",
        "user": {
            "login": user.get("login") or LOGIN,
            "name": clean(user.get("name") or "") or "Prafull Joshi",
            "bio": one_line(user.get("bio") or ""),
            "url": user.get("html_url") or f"https://github.com/{LOGIN}",
            "avatar": avatar_rel or (user.get("avatar_url") or ""),
            "public_repos": int(user.get("public_repos") or 0),
            "joined": format_dt(created) if created else "",
        },
        "repos_origin": origin,
        "repos": repos,
        "activity": activity,
    }
    blob = json.dumps(payload, ensure_ascii=False)
    if EMAIL_RE.search(blob) or FORBIDDEN.search(blob):
        raise SystemExit("Refusing to write data/github.json: public data contains a forbidden string.")
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def main() -> int:
    # Prefer gh's token when running on the box and no env token is set.
    if not token():
        try:
            import subprocess
            got = subprocess.check_output(["gh", "auth", "token"], text=True, timeout=10).strip()
            if got:
                os.environ["GITHUB_TOKEN"] = got
        except (OSError, subprocess.CalledProcessError):
            pass
    payload = build()
    print(
        f"Wrote {OUT_PATH.relative_to(ROOT)}  "
        f"repos={len(payload['repos'])} ({payload['repos_origin']}) "
        f"activity={len(payload['activity'])} "
        f"public_repos={payload['user']['public_repos']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
