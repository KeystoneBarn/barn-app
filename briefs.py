"""Appointment briefs, read live from ClickUp.

The briefs themselves live on the appointment tasks in the ClickUp
"Horse Health Log (All Horses)" list. Claude / ClickUp Brain write them
there; Meghann approves each one (ClickUp custom field "Brief status" =
"Approved"). This app only READS them, so ClickUp stays the one source of
truth and nothing here can drift out of date.

Needs two secrets (Streamlit Settings > Secrets, or environment variables):
    CLICKUP_API_TOKEN   = "pk_..."   # a ClickUp personal API token
    BRIEF_LINK_SECRET   = "any long random string"  # signs vendor links

Without them the rest of the app keeps working; the briefs card just says
it isn't connected yet.
"""

import hashlib
import hmac
import json
import os
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import requests
import streamlit as st

HORSE_HEALTH_LIST_ID = "901715510360"
NOTE_TYPE_FIELD_ID = "c59fdd97-1dab-4492-a0b3-257d62442b36"   # 📋 Animal Note Type
APPOINTMENT_OPTION_ID = "6bf95eed-90e6-401c-a14b-484a7fdcc7f7"  # 🏥Appointment
BRIEF_STATUS_FIELD_NAME = "Brief status"
APPROVED = "approved"
FARM_TZ = ZoneInfo("America/Chicago")
API = "https://api.clickup.com/api/v2"


def _secret(name):
    try:
        if name in st.secrets:
            return st.secrets[name]
    except Exception:
        pass
    return os.environ.get(name)


def is_configured():
    return bool(_secret("CLICKUP_API_TOKEN"))


# ---------------------------------------------------------------------------
# Vendor links: ?brief=<task_id>&k=<signature>
# The signature means a link can't be guessed or edited to open another brief.
# ---------------------------------------------------------------------------
def _sign(task_id):
    secret = (_secret("BRIEF_LINK_SECRET") or "").encode()
    if not secret:
        return None
    return hmac.new(secret, task_id.encode(), hashlib.sha256).hexdigest()[:20]


def vendor_query(task_id):
    """The query string to append to the app's URL for a brief-only link."""
    sig = _sign(task_id)
    return f"?brief={task_id}&k={sig}" if sig else None


def link_is_valid(task_id, sig):
    expected = _sign(task_id or "")
    return bool(expected and sig and hmac.compare_digest(expected, sig))


# ---------------------------------------------------------------------------
# ClickUp reads
# ---------------------------------------------------------------------------
def _get(path, params=None):
    r = requests.get(
        f"{API}{path}",
        headers={"Authorization": _secret("CLICKUP_API_TOKEN")},
        params=params or {},
        timeout=15,
    )
    r.raise_for_status()
    return r.json()


def _brief_status(task):
    """Return the 'Brief status' dropdown's option name, lowercased, or ''."""
    for f in task.get("custom_fields", []):
        if f.get("name", "").strip().lower() != BRIEF_STATUS_FIELD_NAME.lower():
            continue
        val = f.get("value")
        if val is None:
            return ""
        options = (f.get("type_config") or {}).get("options", [])
        for i, o in enumerate(options):
            if o.get("id") == val or o.get("orderindex") == val or i == val:
                return (o.get("name") or "").strip().lower()
        return str(val).strip().lower()
    return ""


def _brief_text(task):
    """The brief is the '## Brief' section of the task description if there
    is one; otherwise the whole description minus the bookkeeping
    'Source: … (cal-id …)' line."""
    md = task.get("markdown_description") or task.get("description") or ""
    m = re.search(r"^#{1,3}\s*Brief\s*$", md, flags=re.M | re.I)
    if m:
        md = md[m.end():]
    md = re.sub(r"^\s*Source:.*cal-id.*$", "", md, flags=re.M)
    return md.strip()


def _when(task):
    due = task.get("due_date")
    if not due:
        return None
    return datetime.fromtimestamp(int(due) / 1000, tz=FARM_TZ)


def _shape(task):
    when = _when(task)
    return {
        "id": task["id"],
        "name": task.get("name", "Appointment"),
        "when": when,
        "when_label": when.strftime("%a %b %-d, %-I:%M %p") if when else "Date TBD",
        "brief": _brief_text(task),
    }


@st.cache_data(ttl=300, show_spinner=False)
def upcoming_briefs(days_back=1, days_ahead=21):
    """Approved briefs for appointments from yesterday through ~3 weeks out."""
    now = datetime.now(FARM_TZ)
    lo = int((now - timedelta(days=days_back)).timestamp() * 1000)
    hi = int((now + timedelta(days=days_ahead)).timestamp() * 1000)
    out, page = [], 0
    while True:
        data = _get(
            f"/list/{HORSE_HEALTH_LIST_ID}/task",
            {
                "page": page,
                "include_closed": "true",
                "include_markdown_description": "true",
                "due_date_gt": lo,
                "due_date_lt": hi,
                "order_by": "due_date",
                "custom_fields": json.dumps([{
                    "field_id": NOTE_TYPE_FIELD_ID,
                    "operator": "=",
                    "value": APPOINTMENT_OPTION_ID,
                }]),
            },
        )
        for t in data.get("tasks", []):
            if _brief_status(t) == APPROVED:
                out.append(_shape(t))
        if data.get("last_page", True) or not data.get("tasks"):
            break
        page += 1
    out.sort(key=lambda b: b["when"] or datetime.max.replace(tzinfo=FARM_TZ))
    return out


@st.cache_data(ttl=120, show_spinner=False)
def one_brief(task_id):
    """A single approved brief, or None (unapproved, missing, not a horse
    appointment)."""
    try:
        t = _get(f"/task/{task_id}", {"include_markdown_description": "true"})
    except Exception:
        return None
    if (t.get("list") or {}).get("id") != HORSE_HEALTH_LIST_ID:
        return None
    if _brief_status(t) != APPROVED:
        return None
    return _shape(t)
