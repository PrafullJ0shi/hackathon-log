#!/usr/bin/env python3
"""Build data/hackathons.json from the register queue, past-entries audit,
manual extras, project links and follow-ups.

Counts and dates on the site come only from the file this script writes.
"""

from __future__ import annotations

import csv
import json
import re
import sys
from collections import defaultdict
from datetime import datetime, date
from pathlib import Path
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Calcutta")
ROOT = Path(__file__).resolve().parents[1]

BOX_QUEUE = Path("/workspace/earning/hackathons-2026-12-05/register-queue.csv")
BOX_PAST = Path("/workspace/earning/past-entries-audit-2026-12-05.csv")
REPO_QUEUE = ROOT / "data" / "sources" / "register-queue.csv"
REPO_PAST = ROOT / "data" / "sources" / "past-entries.sanitized.csv"

FOLLOWUPS_PATH = ROOT / "data" / "manual" / "followups.json"
EXTRAS_PATH = ROOT / "data" / "manual" / "extras.json"
PROJECTS_PATH = ROOT / "data" / "manual" / "projects.json"
OUT_PATH = ROOT / "data" / "hackathons.json"

EMAIL_RE = re.compile(r"\b[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}\b", re.I)
PHONE_RE = re.compile(r"\b(?:\+91[\s-]*)?(?:\d[\s-]*){10,12}\b")
WALLET_RE = re.compile(r"\b0x[a-fA-F0-9]{40}\b")
FORBIDDEN_WORDS = re.compile(
    r"uttaranchal|dehradun|shritej|shirude|arts\s*&\s*science|student\s*id",
    re.I,
)

STATUS_RANK = {
    "skipped": 0,
    "planned": 1,
    "registered": 2,
    "building": 3,
    "submitted": 4,
    "result pending": 5,
    "not selected": 6,
    "won": 7,
}

MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}


def now_ist() -> datetime:
    return datetime.now(IST)


def today_ist() -> date:
    return now_ist().date()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def read_csv(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8-sig")
    return list(csv.DictReader(text.splitlines()))


def clean_text(value: str | None) -> str:
    if not value:
        return ""
    text = str(value)
    text = EMAIL_RE.sub("", text)
    text = WALLET_RE.sub("", text)
    text = FORBIDDEN_WORDS.sub("", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\s+([,.;])", r"\1", text)
    return text.strip()


def assert_clean(payload: object, where: str) -> None:
    blob = json.dumps(payload, ensure_ascii=False)
    if EMAIL_RE.search(blob) or WALLET_RE.search(blob) or FORBIDDEN_WORDS.search(blob):
        raise SystemExit(f"Refusing to write {where}: public data contains a private or forbidden string.")


def norm_name(name: str) -> str:
    s = (name or "").lower().strip()
    s = s.replace("&", " and ")
    s = s.replace("—", " ").replace("–", " ").replace("-", " ")
    s = re.sub(r"[^a-z0-9.]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def name_key(name: str) -> str:
    """A slightly looser key used only for follow-up and project lookup."""
    s = norm_name(name)
    # Drop trailing year and empty genre words that often differ between sources.
    s = re.sub(r"\b(20\d{2})\b", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def norm_url(url: str) -> str:
    u = (url or "").strip().lower()
    u = re.sub(r"^https?://(www\.)?", "", u)
    return u.rstrip("/")


def platform_label(raw: str) -> str:
    s = (raw or "").strip()
    if not s:
        return ""
    known = {
        "unstop": "Unstop",
        "devpost": "Devpost",
        "devfolio": "Devfolio",
        "encode club": "Encode Club",
        "hackquest": "HackQuest",
        "mlh": "MLH",
        "solana foundation": "Solana Foundation",
        "celo": "Celo",
        "loops house": "Celo",
        "other": "Other",
    }
    return known.get(s.lower(), s)


def parse_datetime(raw: str | None) -> datetime | None:
    """Parse a date or date-time that is already in IST, or a clearly labelled timestamp."""
    if not raw:
        return None
    text = clean_text(raw)
    text = text.replace("\u202f", " ").replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text).strip()
    # Cut trailing parenthetical conversions and trailing prose after the first date.
    # Keep the first date-looking chunk.
    # ISO-like: 2026-12-08 19:00 IST  or  2026-12-08 IST
    m = re.search(
        r"(20\d{2})-(\d{2})-(\d{2})(?:[ T](\d{1,2}):(\d{2})(?::(\d{2}))?)?",
        text,
    )
    if m:
        year, month, day = int(m.group(1)), int(m.group(2)), int(m.group(3))
        has_time = m.group(4) is not None
        if has_time:
            hour = int(m.group(4))
            minute = int(m.group(5) or 0)
            second = int(m.group(6) or 0)
        else:
            # Date-only values count until the end of that day in IST.
            # Seconds=59 marks them so the label can stay date-only.
            hour, minute, second = 23, 59, 59
        try:
            return datetime(year, month, day, hour, minute, second, tzinfo=IST)
        except ValueError:
            return None
    # 7 Dec 2026, 11:59 PM IST   or  10 Dec 2026
    m = re.search(
        r"\b(\d{1,2})\s+([A-Za-z]{3,9})\s+(20\d{2})"
        r"(?:,?\s+(\d{1,2}):(\d{2})(?:\s*:\s*(\d{2}))?\s*(AM|PM|am|pm)?)?",
        text,
    )
    if m:
        day = int(m.group(1))
        month = MONTHS.get(m.group(2).lower())
        year = int(m.group(3))
        if not month:
            return None
        has_time = m.group(4) is not None
        if has_time:
            hour = int(m.group(4))
            minute = int(m.group(5) or 0)
            second = int(m.group(6) or 0)
        else:
            hour, minute, second = 23, 59, 59
        ampm = m.group(7)
        if ampm:
            ampm = ampm.upper()
            if ampm == "PM" and hour != 12:
                hour += 12
            if ampm == "AM" and hour == 12:
                hour = 0
        try:
            return datetime(year, month, day, hour, minute, second, tzinfo=IST)
        except ValueError:
            return None
    return None


def format_date(dt: datetime | None, with_time: bool | None = None) -> str:
    if dt is None:
        return ""
    date_only = dt.hour == 23 and dt.minute == 59 and dt.second == 59
    midnight = dt.hour == 0 and dt.minute == 0 and dt.second == 0
    has_time = not date_only and not midnight
    if with_time is False or (with_time is None and not has_time):
        return dt.strftime("%-d %b %Y")
    return dt.strftime("%-d %b %Y, %-I:%M %p").replace("AM", "AM").replace("PM", "PM") + " IST"


def extract_deadlines(claim: str, fallback: str) -> tuple[datetime | None, str, str]:
    """Return (datetime, kind, label) for the next useful deadline."""
    text = clean_text(claim or "")
    candidates: list[tuple[int, str, datetime]] = []

    def add(kind: str, snippet: str, priority: int) -> None:
        dt = parse_datetime(snippet)
        if dt:
            candidates.append((priority, kind, dt))

    # Specific phrases first.
    for kind, pat, pri in (
        ("results", r"Winners scheduled ([^.]+)", 10),
        ("results", r"results(?: scheduled)?(?: on)? ([12].{0,40}?2026)", 10),
        ("submission", r"Submission deadline ([^.]+?)(?:\.|$)", 20),
        ("submission", r"Final submissions close ([^.]+)", 20),
        ("submission", r"Hackathon 5–12 Dec 2026; submission deadline ([^.]+)", 20),
        ("submission", r"Treat ([^.]+?) as the real deadline", 25),
        ("registration", r"Registration closes ([^.]+)", 15),
        ("registration", r"Registration until ([^.]+)", 15),
        ("registration", r"Registration(?: deadline)? ([^.]+)", 12),
        ("other", r"Certificate form closes ([^.]+)", 8),
        ("other", r"Checkpoint 2 due ([^.]+)", 18),
    ):
        m = re.search(pat, text, re.I)
        if m:
            add(kind, m.group(1), pri)

    # If the claim text starts with a bare date, keep it as other.
    if not candidates and text:
        add("other", text, 1)

    fb = parse_datetime(fallback)
    if fb:
        candidates.append((5, "registration", fb))

    if not candidates:
        return None, "", ""

    # Prefer the most informative upcoming date; otherwise the latest past date of highest priority.
    today = now_ist()
    upcoming = [c for c in candidates if c[2] >= today.replace(hour=0, minute=0, second=0, microsecond=0)]
    pool = upcoming or candidates
    # Highest priority, then earliest date among upcoming, or latest among past.
    if upcoming:
        pool.sort(key=lambda c: (-c[0], c[2]))
    else:
        pool.sort(key=lambda c: (-c[0], -c[2].timestamp()))
    _pri, kind, dt = pool[0]
    return dt, kind, format_date(dt)


def map_queue_status(raw: str) -> tuple[str, str]:
    s = (raw or "").strip().lower()
    if s.startswith("skipped-ineligible"):
        return "skipped", "Ineligible"
    if s.startswith("skipped-highschool"):
        return "skipped", "Open to high school students only"
    if s.startswith("skipped-women-only"):
        return "skipped", "Open to women only"
    if s.startswith("skipped-archive"):
        return "skipped", "Listing withdrawn or archived"
    if s.startswith("skipped"):
        return "skipped", "Skipped"
    if s in {"todo", "crypto-task"}:
        return "planned", ""
    if s == "pipeline":
        return "building", ""
    if s.startswith("registered"):
        return "registered", ""
    return "planned", ""


def map_past_status(row: dict) -> str:
    status = (row.get("status") or "").strip().lower()
    result = (row.get("result") or "").strip().lower()
    project = (row.get("project") or "").strip()
    empty_project = (not project) or project.lower().startswith("(none") or project.lower() == "(none)"

    if "ineligible" in status or "not entered" in status:
        return "skipped"
    if "judging" in status:
        return "result pending"
    if "winner" in result and "not listed as a winner" not in result and "no winner" not in result:
        # Do not invent a win from "not listed as a winner".
        if re.search(r"\bwon\b|\bplaced\b|\bfirst\b|\bselected\b", result) and "unknown" not in result:
            return "won"
    if "not selected" in result or "did not place" in result:
        return "not selected"
    if "not submitted" in result or "draft, not submitted" in project.lower():
        return "building" if not empty_project else "registered"
    if "submission not confirmed" in status or "not confirmed submitted" in result:
        return "building" if not empty_project else "registered"
    if result.startswith("submitted") or "round 1 submitted" in result or "cp1 accepted" in result:
        return "submitted"
    if "checked in" in result:
        return "registered"
    if "registered only" in result or "registered —" in result or result.startswith("registered"):
        if "in progress" in project.lower() or "prepared" in project.lower():
            return "building"
        return "registered"
    # Default for ongoing with a real submitted project name.
    if not empty_project and "draft" not in project.lower() and "in progress" not in project.lower() and "prepared" not in project.lower() and "not submitted" not in project.lower():
        # Many Devpost rows are "Project submitted ..."
        what = (row.get("what_submitted") or "").lower()
        if "submitted" in what and "not submitted" not in what:
            return "submitted"
        if "in progress" in project.lower() or "prepared" in project.lower() or "draft" in project.lower():
            return "building"
        return "submitted"
    if "in progress" in project.lower() or "prepared" in project.lower():
        return "building"
    return "registered"


def higher_status(a: str, b: str) -> str:
    if STATUS_RANK.get(b, 0) > STATUS_RANK.get(a, 0):
        return b
    return a


def is_profile_url(url: str) -> bool:
    u = norm_url(url)
    return bool(re.fullmatch(r"devpost\.com/prafulljoshi92", u))


def looks_like_repo(url: str) -> bool:
    u = norm_url(url)
    return u.startswith("github.com/prafullj0shi/") and u.count("/") >= 2


def pick_project(name: str, project: str, url: str, projects_map: dict) -> tuple[str, str]:
    key = name_key(name)
    exact = norm_name(name)
    manual = projects_map.get(exact) or projects_map.get(key)
    if not manual:
        for mk, mv in projects_map.items():
            if mk == key or key.startswith(mk) or mk.startswith(key):
                # Avoid 'zero g hacks' colliding; only accept if one contains the other fully as the start and the manual key is long enough.
                if abs(len(mk.split()) - len(key.split())) <= 4 and (key.startswith(mk) or mk.startswith(key)):
                    # Special-case near-equal titles.
                    if mk.split()[:3] == key.split()[:3]:
                        manual = mv
                        break
    proj = clean_text(project)
    if proj.lower().startswith("(none") or proj.lower() in {"(none)", "(none yet)"}:
        proj = ""
    # Strip parenthetical draft notes from the public project name.
    proj = re.sub(r"\s*\((?:draft|prepared|in progress)[^)]*\)", "", proj, flags=re.I).strip()
    proj = re.sub(r"\s*—.*$", "", proj).strip()
    proj = re.sub(r"\s+idea deck$", "", proj, flags=re.I).strip()
    link = url.strip() if url and not is_profile_url(url) else ""
    if manual:
        proj = proj or manual.get("project") or ""
        if manual.get("project_url"):
            link = manual["project_url"]
    if is_profile_url(link):
        link = ""
    return clean_text(proj), link


def new_event() -> dict:
    return {
        "id": "",
        "name": "",
        "url": "",
        "platform": "",
        "status": "planned",
        "skip_reason": "",
        "deadline": "",
        "deadline_iso": "",
        "deadline_kind": "",
        "project": "",
        "project_url": "",
        "certificate_url": "",
        "result": "",
        "followup_asked_on": "",
        "followup_kind": "",
        "followup_reply": "",
        "source": [],
    }


def event_key(ev: dict) -> tuple:
    return (norm_url(ev.get("url") or ""), norm_name(ev.get("name") or ""))


def find_match(events: list[dict], name: str, url: str) -> dict | None:
    nu, nn = norm_url(url), norm_name(name)
    if nu:
        hits = [e for e in events if norm_url(e.get("url") or "") == nu]
        if len(hits) == 1:
            return hits[0]
    if nn:
        exact = [e for e in events if norm_name(e.get("name") or "") == nn]
        if len(exact) == 1:
            return exact[0]
    # Prefix match only when unique, and only when the shorter title is at least 3 tokens
    # or is a strict prefix plus extra qualifier on one side, and URLs do not conflict.
    if nn:
        cands = []
        for e in events:
            en = norm_name(e.get("name") or "")
            if not en:
                continue
            shorter, longer = (nn, en) if len(nn) <= len(en) else (en, nn)
            if longer.startswith(shorter) and len(shorter.split()) >= 3:
                # If both have URLs and they differ, this is not the same event
                # (e.g. two "Zero-G Hacks" listings).
                eu = norm_url(e.get("url") or "")
                if nu and eu and nu != eu:
                    continue
                cands.append(e)
        if len(cands) == 1:
            return cands[0]
    return None


def write_sanitized_sources(queue_rows: list[dict], past_rows: list[dict]) -> None:
    REPO_QUEUE.parent.mkdir(parents=True, exist_ok=True)
    qfields = ["q", "platform", "name", "url", "reg_deadline", "team", "solo", "status"]
    with REPO_QUEUE.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=qfields, extrasaction="ignore")
        w.writeheader()
        for row in queue_rows:
            w.writerow({k: clean_text(row.get(k, "")) for k in qfields})

    pfields = [
        "name", "platform", "url", "what_submitted", "project", "project_url",
        "status", "result", "claim_deadline_ist",
    ]
    with REPO_PAST.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=pfields, extrasaction="ignore")
        w.writeheader()
        for row in past_rows:
            w.writerow({k: clean_text(row.get(k, "")) for k in pfields})


def build() -> dict:
    queue_path = BOX_QUEUE if BOX_QUEUE.exists() else REPO_QUEUE
    past_path = BOX_PAST if BOX_PAST.exists() else REPO_PAST
    if not queue_path.exists():
        raise SystemExit(f"Missing register queue: tried {BOX_QUEUE} and {REPO_QUEUE}")
    if not past_path.exists():
        raise SystemExit(f"Missing past entries: tried {BOX_PAST} and {REPO_PAST}")

    queue_rows = read_csv(queue_path)
    past_rows = read_csv(past_path)
    followups = read_json(FOLLOWUPS_PATH)
    extras = read_json(EXTRAS_PATH)
    projects_map = {norm_name(k): v for k, v in read_json(PROJECTS_PATH).get("by_event", {}).items()}
    # Also index by name_key
    for k, v in list(projects_map.items()):
        projects_map.setdefault(name_key(k), v)

    # Always emit sanitized copies into the repo (never include organiser emails).
    write_sanitized_sources(queue_rows, past_rows)

    events: list[dict] = []

    def upsert(incoming: dict) -> dict:
        existing = find_match(events, incoming["name"], incoming.get("url") or "")
        if existing is None:
            events.append(incoming)
            return incoming
        # Merge, keeping the stronger status and filling blanks.
        existing["status"] = higher_status(existing["status"], incoming["status"])
        for field in ("url", "platform", "skip_reason", "deadline", "deadline_iso",
                      "deadline_kind", "project", "project_url", "certificate_url", "result"):
            if incoming.get(field) and not existing.get(field):
                existing[field] = incoming[field]
        # Prefer a more precise deadline if the incoming one is earlier and still useful,
        # or if kinds differ and incoming is submission/results vs registration.
        if incoming.get("deadline_iso") and existing.get("deadline_iso"):
            prefer_kinds = {"submission": 2, "results": 3, "other": 1, "registration": 0, "": 0}
            if prefer_kinds.get(incoming.get("deadline_kind") or "", 0) > prefer_kinds.get(existing.get("deadline_kind") or "", 0):
                existing["deadline"] = incoming["deadline"]
                existing["deadline_iso"] = incoming["deadline_iso"]
                existing["deadline_kind"] = incoming["deadline_kind"]
        for src in incoming.get("source") or []:
            if src not in existing["source"]:
                existing["source"].append(src)
        if incoming.get("skip_reason") and existing["status"] == "skipped" and not existing.get("skip_reason"):
            existing["skip_reason"] = incoming["skip_reason"]
        return existing

    # 1. Register queue
    for row in queue_rows:
        name = clean_text(row.get("name"))
        if not name:
            continue
        status, reason = map_queue_status(row.get("status") or "")
        dt, kind, label = extract_deadlines("", row.get("reg_deadline") or "")
        # Queue deadline is a registration deadline unless already classified.
        if dt and not kind:
            kind = "registration"
            label = format_date(dt)
        elif dt and kind == "registration":
            label = format_date(dt)
        ev = new_event()
        ev["name"] = name
        ev["url"] = (row.get("url") or "").strip()
        ev["platform"] = platform_label(row.get("platform") or "")
        ev["status"] = status
        ev["skip_reason"] = reason
        ev["deadline"] = label
        ev["deadline_iso"] = dt.isoformat() if dt else ""
        ev["deadline_kind"] = kind if dt else ""
        ev["source"] = ["register-queue"]
        upsert(ev)

    # 2. Past entries
    for row in past_rows:
        name = clean_text(row.get("name"))
        if not name:
            continue
        status = map_past_status(row)
        reason = "Ineligible" if status == "skipped" else ""
        dt, kind, label = extract_deadlines(row.get("claim_deadline_ist") or "", "")
        project, project_url = pick_project(
            name, row.get("project") or "", row.get("project_url") or "", projects_map
        )
        result_public = ""
        if status == "result pending":
            # Keep a short factual note when a result date is known, nothing invented.
            if kind == "results" and label:
                result_public = f"Results due {label}"
            elif "launchpad" in norm_name(name):
                result_public = "Results due 10 Dec 2026"
            else:
                result_public = "Result pending"
        ev = new_event()
        ev["name"] = name
        ev["url"] = (row.get("url") or "").strip()
        ev["platform"] = platform_label(row.get("platform") or "")
        ev["status"] = status
        ev["skip_reason"] = reason
        ev["deadline"] = label
        ev["deadline_iso"] = dt.isoformat() if dt else ""
        ev["deadline_kind"] = kind if dt else ""
        ev["project"] = project
        ev["project_url"] = project_url
        ev["result"] = result_public
        ev["source"] = ["past-entries"]
        upsert(ev)

    # 3. Extras (e.g. Celo), after the two CSVs so they can fill gaps or add rows.
    for row in extras.get("events") or []:
        name = clean_text(row.get("name"))
        if not name:
            continue
        dt = parse_datetime(row.get("deadline") or "")
        kind = (row.get("deadline_kind") or ("submission" if dt else "")).strip()
        ev = new_event()
        ev["name"] = name
        ev["url"] = (row.get("url") or "").strip()
        ev["platform"] = platform_label(row.get("platform") or "")
        ev["status"] = (row.get("status") or "registered").strip()
        ev["deadline"] = format_date(dt) if dt else clean_text(row.get("deadline") or "")
        ev["deadline_iso"] = dt.isoformat() if dt else ""
        ev["deadline_kind"] = kind if dt else ""
        ev["project"] = clean_text(row.get("project") or "")
        ev["project_url"] = (row.get("project_url") or "").strip()
        ev["certificate_url"] = (row.get("certificate_url") or "").strip()
        ev["source"] = ["extras"]
        upsert(ev)

    # Fill project links from the manual map for any remaining empty rows.
    for ev in events:
        if ev["project"] and ev["project_url"]:
            continue
        project, url = pick_project(ev["name"], ev["project"], ev["project_url"], projects_map)
        ev["project"] = ev["project"] or project
        ev["project_url"] = ev["project_url"] or url

    # 4. Follow-ups
    followup_rows = []
    for item in followups.get("items") or []:
        asked = (item.get("asked_on") or "").strip()
        asked_dt = parse_datetime(asked)
        asked_label = format_date(asked_dt, with_time=False) if asked_dt else asked
        rec = {
            "event": clean_text(item.get("event") or ""),
            "url": (item.get("url") or "").strip(),
            "asked_on": asked_label,
            "asked_on_iso": asked_dt.date().isoformat() if asked_dt else asked,
            "kind": clean_text(item.get("kind") or "Asked for an update"),
            "reply": clean_text(item.get("reply") or "No reply yet"),
        }
        followup_rows.append(rec)
        ev = find_match(events, rec["event"], rec["url"])
        if ev:
            ev["followup_asked_on"] = rec["asked_on"]
            ev["followup_kind"] = rec["kind"]
            ev["followup_reply"] = rec["reply"]
            if rec["url"] and not ev.get("url"):
                ev["url"] = rec["url"]

    # Stable public ids
    events.sort(key=lambda e: (e.get("deadline_iso") or "9999", e["name"].lower()))
    for i, ev in enumerate(events, 1):
        ev["id"] = f"e{i:03d}"
        ev.pop("source", None)  # internal only

    # Sections
    today = today_ist()

    def iso_date(ev: dict) -> date | None:
        if not ev.get("deadline_iso"):
            return None
        try:
            return datetime.fromisoformat(ev["deadline_iso"]).date()
        except ValueError:
            return None

    def is_upcoming(ev: dict) -> bool:
        d = iso_date(ev)
        if ev["status"] == "skipped":
            return False
        return d is not None and d >= today

    def is_active(ev: dict) -> bool:
        return ev["status"] in {"registered", "building", "submitted"}

    def is_done(ev: dict) -> bool:
        return ev["status"] in {"result pending", "won", "not selected"}

    def is_planned(ev: dict) -> bool:
        return ev["status"] == "planned"

    def is_skipped(ev: dict) -> bool:
        return ev["status"] == "skipped"

    def has_cert_slot(ev: dict) -> bool:
        return ev["status"] in {"submitted", "result pending", "won"} or bool(ev.get("certificate_url"))

    def sort_by_deadline(rows: list[dict], empty_last: bool = True) -> list[dict]:
        def key(e: dict):
            iso = e.get("deadline_iso") or ("9999" if empty_last else "")
            return (iso, e["name"].lower())
        return sorted(rows, key=key)

    upcoming = sort_by_deadline([e for e in events if is_upcoming(e)])
    # "Up next" is the nearest upcoming deadlines, limited to a 14-day window
    # plus anything due today, regardless of section.
    window_end = date.fromordinal(today.toordinal() + 14)
    up_next = [e for e in upcoming if (iso_date(e) or date.max) <= window_end]

    # Timeline: unique dates in the next 14 days, highlight next deadline and LaunchPad results.
    marks = []
    seen_dates: set[str] = set()
    next_deadline_iso = up_next[0]["deadline_iso"] if up_next else ""
    next_deadline_day = next_deadline_iso[:10] if next_deadline_iso else ""
    for ev in upcoming:
        d = iso_date(ev)
        if not d or d > window_end:
            continue
        day = d.isoformat()
        highlight = False
        label = ev["name"]
        if ev["deadline_kind"] == "results" or "launchpad" in norm_name(ev["name"]):
            if "launchpad" in norm_name(ev["name"]) and ev["deadline_kind"] in {"results", "other", ""}:
                highlight = True
                label = "LaunchPad results"
        if day == next_deadline_day:
            highlight = True
        if day in seen_dates and not highlight:
            continue
        # If the day was already added, upgrade it to highlighted if needed.
        if day in seen_dates:
            for m in marks:
                if m["iso"][:10] == day and highlight:
                    m["highlight"] = True
                    if "launchpad" in norm_name(ev["name"]):
                        m["label"] = "LaunchPad results"
                        m["kind"] = "results"
            continue
        seen_dates.add(day)
        marks.append({
            "iso": ev["deadline_iso"],
            "date": format_date(datetime.fromisoformat(ev["deadline_iso"]), with_time=False),
            "label": label,
            "kind": ev.get("deadline_kind") or "",
            "highlight": highlight,
        })
    # Ensure at most two highlights: the next deadline day, and LaunchPad if present.
    highlighted = [m for m in marks if m["highlight"]]
    if len(highlighted) > 2:
        keep_days = set()
        if next_deadline_day:
            keep_days.add(next_deadline_day)
        for m in marks:
            if "launchpad" in m["label"].lower():
                keep_days.add(m["iso"][:10])
                break
        for m in marks:
            if m["iso"][:10] not in keep_days:
                m["highlight"] = False

    entered_statuses = {"registered", "building", "submitted", "result pending", "won", "not selected"}
    certificates_issued = sum(1 for e in events if e.get("certificate_url"))
    wins = sum(1 for e in events if e["status"] == "won")

    counts = {
        "events": len(events),
        "entered": sum(1 for e in events if e["status"] in entered_statuses),
        "planned": sum(1 for e in events if e["status"] == "planned"),
        "registered": sum(1 for e in events if e["status"] == "registered"),
        "building": sum(1 for e in events if e["status"] == "building"),
        "submitted": sum(1 for e in events if e["status"] == "submitted"),
        "result_pending": sum(1 for e in events if e["status"] == "result pending"),
        "won": wins,
        "not_selected": sum(1 for e in events if e["status"] == "not selected"),
        "skipped": sum(1 for e in events if e["status"] == "skipped"),
        "certificates": certificates_issued,
        "followups_sent": len(followup_rows),
        "followups_replied": sum(1 for f in followup_rows if f["reply"] and f["reply"].lower() not in {"no reply yet", "none", ""}),
    }

    generated = now_ist()
    payload = {
        "generated_at": generated.isoformat(),
        "generated_at_label": generated.strftime("%-d %b %Y, %-I:%M %p IST"),
        "timezone": "Asia/Calcutta",
        "timezone_note": "All times are in Asia/Calcutta (IST).",
        "counts": counts,
        "notes": {
            "certificates": "No certificates have been issued yet." if certificates_issued == 0 else "",
            "results": "No placements have been recorded yet. LaunchPad Hacks results are due 10 Dec 2026.",
        },
        "timeline": marks,
        "up_next_ids": [e["id"] for e in up_next],
        "active_ids": [e["id"] for e in sort_by_deadline([e for e in events if is_active(e)])],
        "done_ids": [e["id"] for e in sort_by_deadline([e for e in events if is_done(e)])],
        "certificate_ids": [e["id"] for e in sort_by_deadline([e for e in events if has_cert_slot(e)])],
        "planned_ids": [e["id"] for e in sort_by_deadline([e for e in events if is_planned(e)])],
        "skipped_ids": [e["id"] for e in sort_by_deadline([e for e in events if is_skipped(e)])],
        "followups": followup_rows,
        "events": events,
    }
    assert_clean(payload, str(OUT_PATH))
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def main() -> int:
    payload = build()
    c = payload["counts"]
    print(
        f"Wrote {OUT_PATH.relative_to(ROOT)}  "
        f"events={c['events']} entered={c['entered']} planned={c['planned']} "
        f"registered={c['registered']} building={c['building']} submitted={c['submitted']} "
        f"result_pending={c['result_pending']} won={c['won']} skipped={c['skipped']} "
        f"certs={c['certificates']} followups={c['followups_sent']} replies={c['followups_replied']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
