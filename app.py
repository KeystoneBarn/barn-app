import streamlit as st
import os
import uuid
import calendar as cal_module
from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px

import db
import briefs

st.set_page_config(page_title="Barn Home", page_icon="🐴", layout="centered")
db.init_db()
db.seed_if_empty()

# Streamlit Cloud's server runs in UTC — using date.today() directly would
# show "tomorrow" in the evening for anyone west of it. Anchor to the farm's
# actual timezone instead. Adjust this if the farm is ever in a different zone.
FARM_TIMEZONE = "America/Chicago"


def today_local():
    return datetime.now(ZoneInfo(FARM_TIMEZONE)).date()


TODAY = today_local().isoformat()

# ---------------------------------------------------------------------------
# Light CSS — horse colors show up as chip/badge backgrounds via inline style,
# this just cleans up Streamlit's default look a bit.
# ---------------------------------------------------------------------------
st.markdown("""
<style>
    .block-container { padding-top: 3.2rem; max-width: 780px; }
    div[data-testid="stVerticalBlockBorderWrapper"] { border-radius: 14px; }
    .chip { display:inline-block; padding: 3px 10px; border-radius: 999px; font-size: 0.75rem; font-weight: 600; color: white; }
    .badge { display:inline-block; padding: 2px 8px; border-radius: 6px; font-size: 0.7rem; font-weight: 700; color: white; margin-right: 4px; }
    /* Streamlit stacks columns vertically on narrow/mobile widths by default —
       that breaks anything meant to sit side-by-side (button pairs, the
       7-across calendar grid). Force row layout always. */
    div[data-testid="stHorizontalBlock"] { flex-direction: row !important; flex-wrap: nowrap !important; gap: 0.4rem !important; }
    div[data-testid="stHorizontalBlock"] > div[data-testid="column"] { min-width: 0 !important; width: auto !important; }
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Session state
# ---------------------------------------------------------------------------
if "role" not in st.session_state:
    st.session_state.role = None  # None | "staff" | "owner"
if "view" not in st.session_state:
    st.session_state.view = "home"
if "selected_animal" not in st.session_state:
    st.session_state.selected_animal = None


def chip(text, color, size="0.75rem"):
    return f'<span class="chip" style="background:{color}; font-size:{size};">{text}</span>'


def save_upload(uploaded_file, subdir):
    if uploaded_file is None:
        return None
    ext = os.path.splitext(uploaded_file.name)[1]
    fname = f"{uuid.uuid4().hex}{ext}"
    folder = os.path.join(db.UPLOADS_DIR, subdir)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, fname)
    with open(path, "wb") as f:
        f.write(uploaded_file.getbuffer())
    return os.path.join(subdir, fname)


def upload_full_path(rel_path):
    return os.path.join(db.UPLOADS_DIR, rel_path)


# ---------------------------------------------------------------------------
# Login gate
# ---------------------------------------------------------------------------
def login_screen():
    st.title("🐴 Barn Home")
    st.caption("Who's logging in?")
    col1, col2 = st.columns(2)
    with col1:
        if st.button("👩‍🌾 Staff", width='stretch'):
            st.session_state.role = "staff"
            st.rerun()
    with col2:
        with st.popover("🔒 Owner", width='stretch'):
            if db.owner_password_is_default():
                st.warning("First time setup — set your owner password.")
                new_pw = st.text_input("New owner password", type="password", key="new_owner_pw")
                if st.button("Set password"):
                    if new_pw.strip():
                        db.set_owner_password(new_pw.strip())
                        st.session_state.role = "owner"
                        st.rerun()
                    else:
                        st.error("Enter a password first.")
            else:
                pw = st.text_input("Owner password", type="password", key="owner_pw")
                if st.button("Log in"):
                    if db.check_owner_password(pw):
                        st.session_state.role = "owner"
                        st.rerun()
                    else:
                        st.error("Wrong password.")
    st.caption("Staff can log entries, view everything, and edit the whiteboard. Owner Area (Catalog, activity types, med schedules) needs the owner password.")


# ---------------------------------------------------------------------------
# Vendor view: a signed brief-only link (?brief=<task>&k=<sig>) shows just
# that one approved appointment brief — no sign-in, nothing else visible.
# ---------------------------------------------------------------------------
_qp = st.query_params
if "brief" in _qp:
    st.title("🐴 Keystone Barn")
    _tid, _sig = _qp.get("brief", ""), _qp.get("k", "")
    _b = briefs.one_brief(_tid) if briefs.link_is_valid(_tid, _sig) else None
    if not _b:
        st.error("This brief link isn't valid or the brief isn't available. Please ask Meghann for a new link.")
    else:
        st.subheader(_b["name"])
        st.caption(_b["when_label"])
        st.markdown(_b["brief"] or "_No details yet._")
    st.stop()

if st.session_state.role is None:
    login_screen()
    st.stop()


# ---------------------------------------------------------------------------
# Top bar — just navigation, kept minimal so it doesn't collide with
# Streamlit Cloud's own floating toolbar at the very top of the viewport.
# ---------------------------------------------------------------------------
if st.session_state.view == "horse":
    if st.button("← Home"):
        st.session_state.view = "home"
        st.rerun()
else:
    st.markdown("### 🐴 Barn Home")


# ---------------------------------------------------------------------------
# Edit entry dialog (shared between Home search results and the per-horse Log)
# ---------------------------------------------------------------------------
@st.dialog("Edit entry")
def edit_entry_dialog(entry):
    types = [t["name"] for t in db.get_activity_types()]
    new_date = st.date_input("Date", value=datetime.strptime(entry["date"], "%Y-%m-%d").date())
    new_type = st.selectbox("Type", types, index=types.index(entry["type"]) if entry["type"] in types else 0)
    new_details = st.text_area("Details", value=entry["details"], height=100)
    c1, c2, c3 = st.columns([1, 1, 1])
    with c1:
        if st.button("💾 Save", width='stretch'):
            db.update_entry(entry["id"], date=new_date.isoformat(), type=new_type, details=new_details)
            st.rerun()
    with c2:
        if st.button("🗑️ Delete", width='stretch'):
            db.delete_entry(entry["id"])
            st.rerun()
    with c3:
        if st.button("Cancel", width='stretch'):
            st.rerun()


def render_entry_row(e, show_animal=False, key_prefix=""):
    color = db.get_type_color(e["type"])
    cols = st.columns([5, 1])
    with cols[0]:
        line = ""
        if show_animal:
            line += chip(e["animal_name"], e["animal_color"]) + " "
        line += chip(e["type"], color) + f'  <span style="color:#888; font-size:0.8rem;">{e["date"]}</span>'
        st.markdown(line, unsafe_allow_html=True)
        st.write(e["details"])
        if e.get("attachment"):
            full = upload_full_path(e["attachment"])
            if os.path.exists(full):
                if e["attachment"].lower().endswith((".mp4", ".mov", ".webm")):
                    st.video(full)
                else:
                    st.image(full, width=160)
    with cols[1]:
        if st.button("✏️", key=f"edit_{key_prefix}_{e['id']}"):
            edit_entry_dialog(e)
    st.divider()


# ---------------------------------------------------------------------------
# Voice log — dictate (phone keyboard mic works in any text_area), then an
# LLM call splits the transcript into per-horse entries for review.
# ---------------------------------------------------------------------------
def call_claude(prompt, max_tokens=1200):
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        try:
            api_key = st.secrets.get("ANTHROPIC_API_KEY", None)
        except Exception:
            api_key = None
    if not api_key:
        return None, "No ANTHROPIC_API_KEY configured — ask whoever deployed this app to add one in Settings > Secrets."
    try:
        import anthropic
        client = anthropic.Anthropic(api_key=api_key)
        resp = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=max_tokens,
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(b.text for b in resp.content if b.type == "text")
        return text, None
    except Exception as e:
        return None, f"Couldn't reach Claude right now ({e})."


def voice_log_section():
    with st.expander("🎤 Voice log — all horses", expanded=st.session_state.get("voice_open", False)):
        animals = db.get_animals()
        names = [a["name"] for a in animals]
        types = [t["name"] for t in db.get_activity_types()]

        if "voice_parsed" not in st.session_state:
            st.session_state.voice_parsed = None

        if st.session_state.voice_parsed is None:
            st.caption("Talk through everything you did — tap the mic on your phone's keyboard in the box below.")
            vdate = st.date_input("Date", value=today_local(), key="voice_date")
            vtext = st.text_area(
                "Dictation",
                placeholder="e.g. Farrier came and trimmed Tammy and Hugo. Gave Ulyssa her Citrazine...",
                height=140, key="voice_text",
            )
            if st.button("✨ Parse with AI", disabled=not vtext.strip()):
                prompt = (
                    "A barn worker dictated the following note about what they did with several horses today. "
                    "Split it into one entry per horse per distinct thing that happened. "
                    f"The horse roster is: {names}. The allowed activity types are: {types}. "
                    'Return ONLY a JSON array, no other text, no markdown fences. Each item: '
                    '{"animal": "<roster name, best guess even if misheard>", "type": "<one of the allowed types>", '
                    '"details": "<clean one-sentence summary>"}. Make a best guess rather than omitting anything.\n\n'
                    f"Dictation:\n{vtext}"
                )
                text, err = call_claude(prompt)
                if err:
                    st.error(err)
                else:
                    import json as _json
                    cleaned = text.strip()
                    cleaned = cleaned.lstrip("`").rstrip("`")
                    if cleaned.lower().startswith("json"):
                        cleaned = cleaned[4:]
                    try:
                        parsed = _json.loads(cleaned)
                        for p in parsed:
                            p["_date"] = vdate.isoformat()
                            raw = p.get("animal", "")
                            match = next((n for n in names if n.lower() == str(raw).lower()), None)
                            if not match:
                                match = next((n for n in names if n.lower() in str(raw).lower() or str(raw).lower() in n.lower()), "")
                            p["_animal_match"] = match
                            p["_animal_raw"] = raw
                            if p.get("type") not in types:
                                p["type"] = "General Note"
                        st.session_state.voice_parsed = parsed
                        st.rerun()
                    except Exception:
                        st.error("Couldn't parse that into entries — try rephrasing.")
        else:
            st.caption("Check each one before saving — fix the horse or type if anything was misheard.")
            to_remove = []
            for i, p in enumerate(st.session_state.voice_parsed):
                c1, c2, c3 = st.columns([2, 2, 1])
                with c1:
                    options = [""] + names
                    idx = options.index(p["_animal_match"]) if p["_animal_match"] in options else 0
                    label = f'❓ "{p["_animal_raw"]}"' if not p["_animal_match"] else None
                    chosen = st.selectbox("Horse", options, index=idx, key=f"vp_animal_{i}",
                                           format_func=lambda x, lbl=label: (lbl if x == "" and lbl else (x if x else "Choose…")))
                    p["_animal_match"] = chosen
                with c2:
                    tidx = types.index(p["type"]) if p["type"] in types else 0
                    p["type"] = st.selectbox("Type", types, index=tidx, key=f"vp_type_{i}")
                with c3:
                    st.write("")
                    st.write("")
                    if st.button("✕ remove", key=f"vp_rm_{i}"):
                        to_remove.append(i)
                p["details"] = st.text_area("Details", value=p["details"], key=f"vp_details_{i}", height=70)
                st.divider()
            if to_remove:
                st.session_state.voice_parsed = [p for i, p in enumerate(st.session_state.voice_parsed) if i not in to_remove]
                st.rerun()

            cA, cB = st.columns(2)
            with cA:
                if st.button("← Back to dictation"):
                    st.session_state.voice_parsed = None
                    st.rerun()
            with cB:
                if st.button("💾 Save all entries", type="primary"):
                    name_to_id = {a["name"]: a["id"] for a in animals}
                    saved = 0
                    for p in st.session_state.voice_parsed:
                        if p["_animal_match"] and p["details"].strip():
                            db.add_entry(name_to_id[p["_animal_match"]], p["_date"], p["type"], p["details"], created_by=st.session_state.role)
                            saved += 1
                    st.session_state.voice_parsed = None
                    st.success(f"Saved {saved} entries.")
                    st.rerun()


# ---------------------------------------------------------------------------
# Home page
# ---------------------------------------------------------------------------
def quick_add_form(key_prefix, default_animal_name=None):
    all_animals = db.get_animals()
    names = [a["name"] for a in all_animals]
    types = [t["name"] for t in db.get_activity_types()]

    default = [default_animal_name] if default_animal_name else []
    qa_animals = st.multiselect("Horses", names, default=default, key=f"qa_animals_{key_prefix}")

    count_key = f"qa_date_count_{key_prefix}"
    if count_key not in st.session_state:
        st.session_state[count_key] = 1

    st.markdown("**Dates**")
    for i in range(st.session_state[count_key]):
        dc1, dc2 = st.columns([5, 1])
        with dc1:
            st.date_input("Date" if i == 0 else f"Date {i+1}", value=today_local(), key=f"qa_date_{key_prefix}_{i}", label_visibility="collapsed")
        with dc2:
            if st.session_state[count_key] > 1 and i == st.session_state[count_key] - 1:
                if st.button("✕", key=f"qa_date_remove_{key_prefix}_{i}"):
                    st.session_state[count_key] -= 1
                    st.rerun()
    if st.button("＋ Add another date", key=f"qa_date_add_{key_prefix}"):
        st.session_state[count_key] += 1
        st.rerun()
    st.caption("Pick more than one to log the same entry across several days.")

    qa_type = st.selectbox("Type", types, key=f"qa_type_{key_prefix}")
    qa_details = st.text_area("What happened?", key=f"qa_details_{key_prefix}", height=80)
    st.caption("💡 Tip: tap the mic on your phone's keyboard to dictate this.")

    qa_drug, qa_dose = "", ""
    if qa_type == "Treatment":
        catalog_meds = [c["name"] for c in db.get_catalog("Medication")]
        qa_drug = st.selectbox("Drug (starts a new Medication timeline band)", [""] + catalog_meds, key=f"qa_drug_{key_prefix}")
        qa_dose = st.text_input("Dose", key=f"qa_dose_{key_prefix}")

    qa_file = st.file_uploader("Attach a photo/video/file", key=f"qa_file_{key_prefix}", type=None)

    if st.button("Save entry", key=f"qa_save_{key_prefix}", type="primary"):
        if not qa_details.strip() or not qa_animals:
            st.error("Pick at least one horse and enter what happened.")
        else:
            attachment_path = save_upload(qa_file, "entries") if qa_file else ""
            dates_list = [st.session_state[f"qa_date_{key_prefix}_{i}"].isoformat() for i in range(st.session_state[count_key])]
            name_to_id = {a["name"]: a["id"] for a in all_animals}
            for nm in qa_animals:
                aid = name_to_id[nm]
                for d_str in dates_list:
                    db.add_entry(aid, d_str, qa_type, qa_details, attachment=attachment_path or "", created_by=st.session_state.role)
                    if qa_type == "Treatment" and qa_drug:
                        db.change_medication(aid, qa_drug, qa_dose, d_str)
            st.session_state[count_key] = 1
            st.success("Saved.")
            st.rerun()


WEEKDAY_LABELS = ["S", "M", "T", "W", "T", "F", "S"]


def month_calendar_widget(key_prefix, all_entries, color_by="animal", show_animal=True):
    """Real month grid with colored dots on days with activity — click a day
    to see exactly what was logged. color_by='animal' dots by horse color
    (for the all-horses homepage view); color_by='type' dots by entry type
    color (for a single horse's own calendar, where the horse is already
    implied)."""
    month_key = f"{key_prefix}_cal_month"
    day_key = f"{key_prefix}_cal_day"
    if month_key not in st.session_state:
        st.session_state[month_key] = today_local().replace(day=1)
    if day_key not in st.session_state:
        st.session_state[day_key] = None

    month = st.session_state[month_key]
    nav1, nav2, nav3 = st.columns([1, 3, 1])
    with nav1:
        if st.button("‹", key=f"{key_prefix}_cal_prev"):
            st.session_state[month_key] = (month - timedelta(days=1)).replace(day=1)
            st.rerun()
    with nav2:
        st.markdown(f"<div style='text-align:center; font-weight:700;'>{month.strftime('%B %Y')}</div>", unsafe_allow_html=True)
    with nav3:
        if st.button("›", key=f"{key_prefix}_cal_next"):
            st.session_state[month_key] = (month.replace(day=28) + timedelta(days=4)).replace(day=1)
            st.rerun()

    entries_by_date = {}
    for e in all_entries:
        entries_by_date.setdefault(e["date"], []).append(e)

    first_weekday_mon0, days_in_month = cal_module.monthrange(month.year, month.month)
    first_dow_sun0 = (first_weekday_mon0 + 1) % 7  # convert Monday=0 to Sunday=0

    headers = st.columns(7)
    for h, label in zip(headers, WEEKDAY_LABELS):
        h.markdown(f"<div style='text-align:center; font-size:0.7rem; font-weight:700; color:#888;'>{label}</div>", unsafe_allow_html=True)

    today_str = today_local().isoformat()
    day_num = 1
    while day_num <= days_in_month:
        row = st.columns(7)
        for dow in range(7):
            with row[dow]:
                if (day_num == 1 and dow < first_dow_sun0) or day_num > days_in_month:
                    st.write("")
                    continue
                d_str = date(month.year, month.month, day_num).isoformat()
                day_entries = entries_by_date.get(d_str, [])
                seen_colors = []
                for e in day_entries:
                    c = db.get_type_color(e["type"]) if color_by == "type" else e.get("animal_color", "#888")
                    if c not in seen_colors:
                        seen_colors.append(c)
                label = f"🔸{day_num}" if d_str == today_str else str(day_num)
                if st.button(label, key=f"{key_prefix}_day_{d_str}", width='stretch'):
                    st.session_state[day_key] = None if st.session_state[day_key] == d_str else d_str
                    st.rerun()
                if seen_colors:
                    dots = "".join(
                        f'<span style="display:inline-block;width:5px;height:5px;border-radius:50%;'
                        f'background:{c};margin:0 1px;"></span>' for c in seen_colors[:5]
                    )
                    st.markdown(f'<div style="text-align:center; margin-top:-6px;">{dots}</div>', unsafe_allow_html=True)
                day_num += 1

    sel = st.session_state[day_key]
    if sel:
        st.markdown("---")
        st.markdown(f"**{sel}**")
        day_entries = entries_by_date.get(sel, [])
        if not day_entries:
            st.caption("Nothing logged this day.")
        for e in day_entries:
            render_entry_row(e, show_animal=show_animal, key_prefix=f"{key_prefix}cal")


def age_years(dob_str):
    try:
        dob = datetime.strptime(dob_str, "%Y-%m-%d").date()
        today = today_local()
        return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
    except Exception:
        return None


def render_timeline_html(med_courses, feed_history, hay_batches):
    """Mobile-friendly timeline — proportional colored bars per lane, built
    with plain HTML/CSS instead of a Plotly Gantt chart (which needs a wide
    desktop viewport to read; on a narrow phone screen it just doesn't work)."""
    tracks = [("Medication", med_courses, "#F59E0B"), ("Feed", feed_history, "#4B5563"), ("Hay", hay_batches, "#22C55E")]
    all_dates = []
    for _, rows, _ in tracks:
        for r in rows:
            all_dates.append(r["start"])
            all_dates.append(r["end"] or TODAY)
    if not all_dates:
        st.caption("Nothing on the timeline yet.")
        return

    domain_start = min(all_dates)
    domain_end = max(all_dates + [TODAY])
    start_dt = datetime.strptime(domain_start, "%Y-%m-%d")
    end_dt = datetime.strptime(domain_end, "%Y-%m-%d")
    span_days = (end_dt - start_dt).days or 1

    html = (
        f'<div style="font-size:0.7rem;color:#888;display:flex;justify-content:space-between;margin-bottom:4px;">'
        f'<span>{domain_start}</span><span>Today</span></div>'
    )
    for label, rows, color in tracks:
        lanes = {}
        for r in rows:
            lanes.setdefault(r["lane"], []).append(r)
        html += f'<div style="font-size:0.75rem;font-weight:700;color:#999;margin-top:8px;">{label}</div>'
        if not lanes:
            html += '<div style="font-size:0.72rem;color:#666;font-style:italic;">Nothing logged.</div>'
        for lane_name, items in lanes.items():
            html += (
                '<div style="display:flex;align-items:center;gap:6px;margin:3px 0;">'
                f'<span style="font-size:0.65rem;color:#999;width:64px;flex-shrink:0;overflow:hidden;'
                f'text-overflow:ellipsis;white-space:nowrap;">{lane_name}</span>'
                '<div style="position:relative;flex:1;height:22px;background:rgba(255,255,255,0.06);border-radius:4px;">'
            )
            for it in items:
                s_dt = datetime.strptime(it["start"], "%Y-%m-%d")
                e_dt = datetime.strptime(it["end"], "%Y-%m-%d") if it["end"] else end_dt
                left_pct = max(0.0, (s_dt - start_dt).days / span_days * 100)
                width_pct = max(2.0, (e_dt - s_dt).days / span_days * 100)
                ongoing = not it["end"]
                border = "border-right:2px dashed rgba(255,255,255,0.8);" if ongoing else ""
                detail_short = (it["detail"][:22] + "…") if len(it["detail"]) > 22 else it["detail"]
                html += (
                    f'<div title="{it["detail"]} ({it["start"]} – {it["end"] or "ongoing"})" '
                    f'style="position:absolute; left:{left_pct}%; width:{width_pct}%; top:1px; bottom:1px; '
                    f'background:{color}; opacity:0.88; border-radius:4px; {border} '
                    f'display:flex; align-items:center; padding-left:5px; overflow:hidden;">'
                    f'<span style="font-size:0.62rem; color:white; white-space:nowrap; font-weight:600;">{detail_short}</span></div>'
                )
            html += "</div></div>"
    html += (
        '<div style="font-size:0.65rem;color:#777;margin-top:6px;">Dashed edge = still active.</div>'
    )
    st.markdown(html, unsafe_allow_html=True)


def home_page():
    # Weather & pasture — real live data (Open-Meteo, free, no key), kept
    # deliberately compact — this is a glance-at-it widget, not a report.
    with st.container(border=True):
        st.subheader("🌤️ Weather & Pasture")
        cond = db.fetch_live_conditions()

        if cond is None:
            st.error("Couldn't reach the weather service right now — showing nothing rather than stale/fake data. Try refreshing in a bit.")
        else:
            temp_str = f'{cond["temp_f"]:.0f}°F' if cond.get("temp_f") is not None else "—"
            hi = cond.get("today_high")
            lo = cond.get("today_low")
            hilo_str = f'{hi:.0f}°/{lo:.0f}°' if hi is not None and lo is not None else "—"
            hum_str = f'{cond["humidity_pct"]:.0f}%' if cond.get("humidity_pct") is not None else "—"
            aqi_str = f'{cond["aqi"]:.0f}' if cond.get("aqi") is not None else "—"
            pollen_str = cond.get("pollen_dominant") or "—"

            st.markdown(
                f'<div style="display:flex; align-items:center; gap:12px;">'
                f'<div style="font-size:2rem; line-height:1;">{cond.get("icon","🌡️")}</div>'
                f'<div style="font-size:1.5rem; font-weight:700; white-space:nowrap;">{temp_str}</div>'
                f'<div style="font-size:0.72rem; color:#999; line-height:1.35;">'
                f'High/Low {hilo_str} · Humidity {hum_str}<br>AQI {aqi_str} · Pollen {pollen_str}'
                f'</div></div>',
                unsafe_allow_html=True,
            )

            risk = db.fructan_risk(cond)
            if risk:
                st.markdown(
                    f'<div style="background:{risk["color"]}22; border:1px solid {risk["color"]}; border-radius:8px; '
                    f'padding:6px 10px; margin-top:6px; font-size:0.78rem;">'
                    f'<span style="color:{risk["color"]}; font-weight:700;">🌾 Fructan Risk: {risk["level"]}</span>'
                    f' <span style="color:#999;">— night low {risk["night_low"]:.0f}°F'
                    f'{", sunny" if risk["sunny"] else ""}{", dry" if risk["dry"] else ""}</span>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

        note_key = "editing_pasture_note"
        pasture_note = db.get_setting("pasture_note", "")
        if not st.session_state.get(note_key):
            pc1, pc2 = st.columns([5, 1])
            with pc1:
                st.caption(f"📋 {pasture_note}" if pasture_note else "_No pasture note._")
            with pc2:
                if st.button("✏️", key="edit_pasture_note_btn"):
                    st.session_state[note_key] = True
                    st.rerun()
        else:
            new_note = st.text_area("Pasture note", value=pasture_note, key="pasture_note_input", label_visibility="collapsed")
            c1, c2 = st.columns(2)
            with c1:
                if st.button("Save", key="save_pasture_note"):
                    db.set_setting("pasture_note", new_note)
                    st.session_state[note_key] = False
                    st.rerun()
            with c2:
                if st.button("Cancel", key="cancel_pasture_note"):
                    st.session_state[note_key] = False
                    st.rerun()

        if st.session_state.role == "owner":
            with st.expander("📍 Farm location"):
                cur_lat, cur_lon = db.get_farm_location()
                st.caption("Set to your farm's actual coordinates for accurate local weather/AQI/pollen.")
                loc_lat = st.number_input("Latitude", value=cur_lat, format="%.4f", key="farm_lat_input")
                loc_lon = st.number_input("Longitude", value=cur_lon, format="%.4f", key="farm_lon_input")
                if st.button("Save location", key="save_farm_location"):
                    db.set_farm_location(loc_lat, loc_lon)
                    st.success("Saved — refresh to see updated conditions.")

    # Meds due
    with st.container(border=True):
        st.subheader("Meds Due")
        short_term = db.active_short_term_meds(TODAY)
        recurring = db.due_recurring_meds(TODAY)
        if not short_term and not recurring:
            st.caption("Nothing due right now.")
        for m in short_term:
            st.markdown(
                f'{chip(m["animal_name"], m["animal_color"])} **{m["drug"]}**'
                f'{" — " + m["notes"] if m["notes"] else ""} — '
                f'*{"last day" if m["days_left"] == 0 else str(m["days_left"]) + " days left"}*',
                unsafe_allow_html=True,
            )
        for m in recurring:
            st.markdown(
                f'{chip(m["animal_name"], m["animal_color"])} **{m["drug"]}**'
                f'{" — " + m["notes"] if m["notes"] else ""} — :red[**Due today**]',
                unsafe_allow_html=True,
            )
        st.caption("Manage these schedules from a horse's Owner Area.")

    # Upcoming appointment briefs — read live from ClickUp; only briefs
    # Meghann has approved show up here.
    with st.container(border=True):
        st.subheader("🩺 Upcoming Appointments")
        if not briefs.is_configured():
            st.caption("Not connected to ClickUp yet — add CLICKUP_API_TOKEN in the app's secrets.")
        else:
            try:
                upcoming = briefs.upcoming_briefs()
            except Exception:
                upcoming = None
                st.error("Couldn't reach ClickUp right now — showing nothing rather than stale briefs. Try refreshing in a bit.")
            if upcoming is not None and not upcoming:
                st.caption("No approved appointment briefs in the next 3 weeks.")
            for b in upcoming or []:
                with st.expander(f'{b["when_label"]} — {b["name"]}'):
                    st.markdown(b["brief"] or "_No details yet._")
                    if st.session_state.role == "owner":
                        q = briefs.vendor_query(b["id"])
                        if q:
                            st.caption("Brief-only link for the vendor — add this to the end of the app's web address:")
                            st.code(q, language=None)
                        else:
                            st.caption("Add BRIEF_LINK_SECRET in the app's secrets to make vendor links.")

    # Staff whiteboard — editable by anyone
    with st.container(border=True):
        st.subheader("📋 Staff Note")
        current = db.get_setting("staff_note", "")
        edit_key = "editing_staff_note"
        if not st.session_state.get(edit_key):
            st.write(current if current else "_Nothing posted — tap Edit to leave a note._")
            if st.button("✏️ Edit", key="edit_staff_note_btn"):
                st.session_state[edit_key] = True
                st.rerun()
        else:
            new_note = st.text_area("Note for whoever's in the barn", value=current, key="staff_note_input")
            c1, c2 = st.columns(2)
            with c1:
                if st.button("Save", key="save_staff_note"):
                    db.set_setting("staff_note", new_note)
                    st.session_state[edit_key] = False
                    st.rerun()
            with c2:
                if st.button("Cancel", key="cancel_staff_note"):
                    st.session_state[edit_key] = False
                    st.rerun()

    # Voice log & Quick log — side by side
    vcol, qcol = st.columns(2)
    with vcol:
        voice_log_section()
    with qcol:
        with st.expander("➕ Quick log"):
            quick_add_form(key_prefix="home")

    # Calendar — all horses, real month grid with colored dots
    with st.container(border=True):
        st.subheader("📅 Calendar — All Horses")
        all_entries = db.get_entries()
        month_calendar_widget("home", all_entries)

    # Horse links
    with st.container(border=True):
        st.subheader("Horses")
        animals = db.get_animals()
        # Style each horse's button with its own color, keyed via Streamlit's
        # st-key-<key> class so the whole chip is one tappable target.
        style_rules = "".join(
            f'div[class*="st-key-open_{a["id"]}"] button {{ '
            f'background-color:{a["color"]} !important; color:white !important; '
            f'border:none !important; font-weight:700 !important; }}\n'
            for a in animals
        )
        st.markdown(f"<style>{style_rules}</style>", unsafe_allow_html=True)

        cols = st.columns(3)
        for i, a in enumerate(animals):
            with cols[i % 3]:
                if st.button(a["name"], key=f"open_{a['id']}", width='stretch'):
                    st.session_state.selected_animal = a["id"]
                    st.session_state.view = "horse"
                    st.rerun()

    # Search
    with st.container(border=True):
        st.subheader("🔍 Search")
        query = st.text_input("Search everything logged, any horse…", key="search_query")
        if query.strip():
            results = db.search_entries(query)
            if not results:
                st.caption("No matches.")
            for e in results:
                render_entry_row(e, show_animal=True, key_prefix="search")

    # Signed-in status + log out — lives here only, not repeated on every page
    st.markdown("---")
    role_label = "Owner" if st.session_state.role == "owner" else "Staff"
    st.caption(f"Signed in: **{role_label}**")
    if st.button("Log out", key="logout"):
        st.session_state.role = None
        st.rerun()


# ---------------------------------------------------------------------------
# Horse page
# ---------------------------------------------------------------------------
def horse_page(animal_id):
    animal = db.get_animal(animal_id)
    if not animal:
        st.error("Horse not found.")
        return
    color = animal["color"]

    # Fetch once, shared by several sections below
    med_courses = db.get_med_courses(animal_id)
    feed_history = db.get_feed_history(animal_id)
    hay_batches = db.get_hay_batches(animal_id)
    weight_logs = db.get_weight_logs(animal_id)
    insulin_logs = db.get_lab_results(animal_id, "Insulin")
    env_logs = db.get_env_logs()

    # ---- Banner + custom note (from Passport) ----
    st.markdown(
        f'<div style="background:{color}; border-radius:14px; padding:18px; color:white; margin-bottom:14px;">'
        f'<h2 style="margin:0; color:white;">{animal["name"]}</h2>'
        f'<div>{animal["breed"]} · {animal["height"]}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )
    note_key = f"editing_banner_{animal_id}"
    if not st.session_state.get(note_key):
        st.info(animal["banner_note"] or "No current goal/status set.")
        if st.button("✏️ Edit goal/status note", key=f"edit_banner_btn_{animal_id}"):
            st.session_state[note_key] = True
            st.rerun()
    else:
        new_note = st.text_area("Current goal or status", value=animal["banner_note"], key=f"banner_input_{animal_id}")
        c1, c2 = st.columns(2)
        with c1:
            if st.button("Save", key=f"save_banner_{animal_id}"):
                db.update_animal_profile(animal_id, banner_note=new_note)
                st.session_state[note_key] = False
                st.rerun()
        with c2:
            if st.button("Cancel", key=f"cancel_banner_{animal_id}"):
                st.session_state[note_key] = False
                st.rerun()

    # ---- Quick add / Voice add — collapsed, side by side, not full-screen ----
    vcol, qcol = st.columns(2)
    with vcol:
        voice_log_section()
    with qcol:
        with st.expander("➕ Quick add"):
            quick_add_form(key_prefix=str(animal_id), default_animal_name=animal["name"])

    # ---- Feed & Medication Schedule ----
    with st.container(border=True):
        st.subheader("🥣 Feed & Medication Schedule")

        def current_lane(rows, lane):
            matches = [r for r in rows if r["lane"] == lane]
            return matches[-1] if matches else None

        st.caption("Medication only changes from a Treatment entry above. Feed and hay change here.")
        med_lanes = sorted(set(r["lane"] for r in med_courses))
        for lane in med_lanes:
            cur = current_lane(med_courses, lane)
            st.markdown(f'{chip(lane, "#F59E0B")} {cur["detail"] if cur else ""}', unsafe_allow_html=True)
        if not med_lanes:
            st.caption("No medications on record.")

        with st.expander("Change feed"):
            feed_lanes_existing = sorted(set(r["lane"] for r in feed_history)) or ["Grain"]
            fc1, fc2 = st.columns(2)
            with fc1:
                feed_lane = st.text_input("Lane (existing or new)", value=feed_lanes_existing[0], key=f"feed_lane_{animal_id}")
            with fc2:
                feed_date = st.date_input("Effective date", value=today_local(), key=f"feed_date_{animal_id}")
            catalog_feed = [c["name"] for c in db.get_catalog("Feed") + db.get_catalog("Supplement")]
            feed_item = st.selectbox("Feed/supplement", [""] + catalog_feed, key=f"feed_item_{animal_id}")
            feed_amount = st.text_input("Amount", key=f"feed_amount_{animal_id}")
            if st.button("Save feed change", key=f"feed_save_{animal_id}"):
                if feed_item:
                    detail = f"{feed_item} — {feed_amount}" if feed_amount else feed_item
                    db.change_feed(animal_id, feed_lane, detail, feed_date.isoformat())
                    db.add_entry(animal_id, feed_date.isoformat(), "Feed Change", f"{feed_lane} changed to {detail}")
                    st.rerun()

        for lane in sorted(set(r["lane"] for r in feed_history)):
            cur = current_lane(feed_history, lane)
            st.markdown(f'{chip(lane, "#4B5563")} {cur["detail"] if cur else ""}', unsafe_allow_html=True)

        with st.expander("Change hay"):
            hay_lanes_existing = sorted(set(r["lane"] for r in hay_batches)) or ["Hay"]
            hc1, hc2 = st.columns(2)
            with hc1:
                hay_lane = st.text_input("Lane (existing or new)", value=hay_lanes_existing[0], key=f"hay_lane_{animal_id}")
            with hc2:
                hay_date = st.date_input("Effective date", value=today_local(), key=f"hay_date_{animal_id}")
            catalog_hay = [c["name"] for c in db.get_catalog("Hay")]
            hay_item = st.selectbox("Hay batch", [""] + catalog_hay, key=f"hay_item_{animal_id}")
            if st.button("Save hay change", key=f"hay_save_{animal_id}"):
                if hay_item:
                    db.change_hay(animal_id, hay_lane, hay_item, hay_date.isoformat())
                    db.add_entry(animal_id, hay_date.isoformat(), "Feed Change", f"{hay_lane} changed to {hay_item}")
                    st.rerun()

        for lane in sorted(set(r["lane"] for r in hay_batches)):
            cur = current_lane(hay_batches, lane)
            st.markdown(f'{chip(lane, "#22C55E")} {cur["detail"] if cur else ""}', unsafe_allow_html=True)

    # ---- Calendar (this horse) — dots colored by entry TYPE ----
    with st.container(border=True):
        st.subheader("📅 Calendar")
        month_calendar_widget(f"horse{animal_id}", db.get_entries(animal_id), color_by="type", show_animal=False)

    # ---- Passport — compact key details, tap in for full sections ----
    with st.container(border=True):
        st.subheader("🪪 Passport")
        age = age_years(animal["dob"])
        pc1, pc2, pc3, pc4 = st.columns(4)
        pc1.metric("Breed", animal["breed"] or "—")
        pc2.metric("Age", f"{age} yrs" if age is not None else "—")
        pc3.metric("Height", animal["height"] or "—")
        first_condition = animal["conditions"].split(",")[0].strip() if animal["conditions"] else "—"
        pc4.metric("Conditions", first_condition)

        with st.expander("View full Passport"):
            tab_profile, tab_remarks, tab_tack = st.tabs(["Profile", "Remarks", "Tack"])

            with tab_profile:
                edit_key = f"editing_passport_{animal_id}"
                if not st.session_state.get(edit_key):
                    c1, c2, c3 = st.columns(3)
                    c1.markdown(f"**Breed**\n\n{animal['breed'] or '_Not set_'}")
                    c2.markdown(f"**DOB**\n\n{animal['dob'] or '_Not set_'}")
                    c3.markdown(f"**Height**\n\n{animal['height'] or '_Not set_'}")
                    c1.markdown(f"**Discipline**\n\n{animal['discipline'] or '_Not set_'}")
                    c2.markdown(f"**Tack**\n\n{animal['tack'] or '_Not set_'}")
                    c3.markdown(f"**Conditions**\n\n{animal['conditions'] or '_Not set_'}")
                    if st.button("✏️ Edit Passport", key=f"edit_passport_btn_{animal_id}"):
                        st.session_state[edit_key] = True
                        st.rerun()
                else:
                    breed = st.text_input("Breed", value=animal["breed"], key=f"pp_breed_{animal_id}")
                    dob = st.text_input("DOB (YYYY-MM-DD)", value=animal["dob"], key=f"pp_dob_{animal_id}")
                    height = st.text_input("Height", value=animal["height"], key=f"pp_height_{animal_id}")
                    discipline = st.text_input("Discipline", value=animal["discipline"], key=f"pp_discipline_{animal_id}")
                    tack = st.text_input("Tack", value=animal["tack"], key=f"pp_tack_{animal_id}")
                    conditions = st.text_input("Conditions (comma-separated)", value=animal["conditions"], key=f"pp_conditions_{animal_id}")
                    c1, c2 = st.columns(2)
                    with c1:
                        if st.button("Save Passport", key=f"pp_save_{animal_id}"):
                            db.update_animal_profile(animal_id, breed=breed, dob=dob, height=height,
                                                      discipline=discipline, tack=tack, conditions=conditions)
                            st.session_state[edit_key] = False
                            st.rerun()
                    with c2:
                        if st.button("Cancel", key=f"pp_cancel_{animal_id}"):
                            st.session_state[edit_key] = False
                            st.rerun()

            with tab_remarks:
                remarks_edit_key = f"editing_remarks_{animal_id}"
                if not st.session_state.get(remarks_edit_key):
                    st.markdown(animal["remarks"] or "_Nothing noted — handling notes, quirks, care reminders go here._")
                    if st.button("✏️ Edit Remarks", key=f"edit_remarks_btn_{animal_id}"):
                        st.session_state[remarks_edit_key] = True
                        st.rerun()
                else:
                    remarks = st.text_area("Remarks", value=animal["remarks"], key=f"pp_remarks_{animal_id}")
                    rc1, rc2 = st.columns(2)
                    with rc1:
                        if st.button("Save", key=f"remarks_save_{animal_id}"):
                            db.update_animal_profile(animal_id, remarks=remarks)
                            st.session_state[remarks_edit_key] = False
                            st.rerun()
                    with rc2:
                        if st.button("Cancel", key=f"remarks_cancel_{animal_id}"):
                            st.session_state[remarks_edit_key] = False
                            st.rerun()

            with tab_tack:
                tack_items = db.get_tack_items(animal_id)
                for t in tack_items:
                    tc1, tc2 = st.columns([4, 1])
                    with tc1:
                        st.write(f"**{t['name']}**")
                        if t["notes"]:
                            st.caption(t["notes"])
                        for img in t["images"]:
                            full = upload_full_path(img)
                            if os.path.exists(full):
                                st.image(full, width=100)
                    with tc2:
                        if st.button("🗑️", key=f"tack_del_{t['id']}"):
                            db.delete_tack_item(t["id"])
                            st.rerun()
                with st.expander("Add tack item"):
                    tack_name = st.text_input("Item name", key=f"tack_name_{animal_id}")
                    tack_notes = st.text_area("Notes", key=f"tack_notes_{animal_id}", height=60)
                    tack_files = st.file_uploader("Photos", key=f"tack_files_{animal_id}", accept_multiple_files=True)
                    if st.button("Add", key=f"tack_add_{animal_id}"):
                        if tack_name.strip():
                            paths = [save_upload(f, "tack") for f in (tack_files or [])]
                            db.add_tack_item(animal_id, tack_name, tack_notes, paths)
                            st.rerun()

    # ---- AI summary of health/status ----
    with st.container(border=True):
        st.subheader("✨ AI Summary")
        ai1, ai2 = st.columns(2)
        with ai1:
            if st.button("🩺 Health summary", key=f"health_summary_{animal_id}"):
                payload = {
                    "animal": animal,
                    "recent_entries": db.get_entries(animal_id)[:15],
                    "latest_weight": weight_logs[-1] if weight_logs else None,
                    "latest_insulin": insulin_logs[-1] if insulin_logs else None,
                    "active_medications": [m for m in med_courses if not m["end"]],
                }
                import json as _json
                prompt = (
                    "You are a barn manager's assistant. Given this horse's profile and recent log data (JSON below), "
                    "write a short, plain-language current health/status summary — 2-4 sentences, no headers, no bullet points. "
                    "Mention anything notable (ongoing conditions, active medications, recent symptoms), but don't speculate "
                    "beyond what the data shows.\n\n" + _json.dumps(payload, default=str)
                )
                text, err = call_claude(prompt)
                if err:
                    st.error(err)
                else:
                    st.markdown(text)
        with ai2:
            if st.button("📊 Analyze trends", key=f"analyze_{animal_id}"):
                payload = {
                    "animal": animal,
                    "entries": db.get_entries(animal_id)[:30],
                    "weight_logs": weight_logs,
                    "insulin_logs": insulin_logs,
                    "med_courses": med_courses,
                    "feed_history": feed_history,
                    "hay_batches": hay_batches,
                }
                import json as _json
                prompt = (
                    "You are a careful veterinary data analyst. Given this horse's log data (JSON below), "
                    "identify the most likely correlations between medication dose changes, hay/feed batch "
                    "changes, and the lab/weight trends. Call out effectiveness of treatments where the data "
                    "supports it, and flag anything where the data is ambiguous. Keep it to 4-6 short bullets, "
                    "plain language, no headers.\n\n" + _json.dumps(payload, default=str)
                )
                text, err = call_claude(prompt)
                if err:
                    st.error(err)
                else:
                    st.markdown(text)

    # ---- Trend chart ----
    with st.container(border=True):
        st.subheader("📈 Trend")

        metric_options = ["Weight", "Insulin", "High Temp", "AQI"]
        chosen_metrics = st.multiselect("Compare", metric_options, default=["Weight"], key=f"trend_metrics_{animal_id}")
        band_options = ["Medication", "Feed", "Hay"]
        chosen_bands = st.multiselect("Bands", band_options, default=["Medication", "Hay"], key=f"trend_bands_{animal_id}")

        fig = go.Figure()
        if "Weight" in chosen_metrics and weight_logs:
            df = pd.DataFrame(weight_logs)
            fig.add_trace(go.Scatter(x=df["date"], y=df["weight"], name="Weight (lb)", mode="lines+markers",
                                      line=dict(color=color, width=3), marker=dict(size=7)))
        if "Insulin" in chosen_metrics and insulin_logs:
            df = pd.DataFrame(insulin_logs)
            fig.add_trace(go.Scatter(x=df["date"], y=df["value"], name="Insulin (uIU/mL)", mode="lines+markers",
                                      yaxis="y2", line=dict(color="#F43F5E", width=3), marker=dict(size=7)))
        if "High Temp" in chosen_metrics and env_logs:
            df = pd.DataFrame(env_logs)
            fig.add_trace(go.Scatter(x=df["date"], y=df["high_temp"], name="High Temp (°F)", mode="lines",
                                      yaxis="y3", line=dict(color="#F59E0B", width=2, dash="dot")))
        if "AQI" in chosen_metrics and env_logs:
            df = pd.DataFrame(env_logs)
            fig.add_trace(go.Scatter(x=df["date"], y=df["aqi"], name="AQI", mode="lines",
                                      yaxis="y4", line=dict(color="#8B5CF6", width=2, dash="dot")))

        band_defs = []
        if "Medication" in chosen_bands:
            band_defs.append((med_courses, "rgba(245,158,11,0.16)"))
        if "Feed" in chosen_bands:
            band_defs.append((feed_history, "rgba(75,85,99,0.12)"))
        if "Hay" in chosen_bands:
            band_defs.append((hay_batches, "rgba(34,197,94,0.16)"))
        for rows, fillcolor in band_defs:
            for r in rows:
                fig.add_vrect(x0=r["start"], x1=r["end"] or TODAY, fillcolor=fillcolor, line_width=0)

        fig.update_layout(
            height=380, margin=dict(l=10, r=10, t=10, b=10),
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            font=dict(family="sans-serif", size=12),
            hovermode="x unified",
            xaxis=dict(rangeslider=dict(visible=True, thickness=0.08), type="date", gridcolor="rgba(128,128,128,0.15)"),
            yaxis=dict(gridcolor="rgba(128,128,128,0.15)"),
            yaxis2=dict(overlaying="y", side="right", showgrid=False),
            yaxis3=dict(overlaying="y", side="right", showgrid=False, position=0.97),
            yaxis4=dict(overlaying="y", side="right", showgrid=False, position=0.94),
            legend=dict(orientation="h", y=-0.25),
        )
        st.plotly_chart(fig, width='stretch', config={"displayModeBar": False})

    # ---- Timeline — mobile-friendly HTML bars, not a cramped Plotly Gantt ----
    with st.container(border=True):
        st.subheader("📊 Timeline")
        render_timeline_html(med_courses, feed_history, hay_batches)

    # ---- Owner Area ----
    if st.session_state.role == "owner":
        with st.expander("🔒 Owner Area — Catalog, Activity Types, Med Schedules"):
            st.markdown("**Catalog**")
            cat_tab1, cat_tab2, cat_tab3, cat_tab4 = st.tabs(["Feed", "Supplement", "Medication", "Hay"])
            for tab, cat in zip([cat_tab1, cat_tab2, cat_tab3, cat_tab4], ["Feed", "Supplement", "Medication", "Hay"]):
                with tab:
                    items = db.get_catalog(cat)
                    for it in items:
                        ic1, ic2 = st.columns([4, 1])
                        with ic1:
                            st.write(it["name"])
                            for img in it["images"]:
                                full = upload_full_path(img)
                                if os.path.exists(full):
                                    st.image(full, width=80)
                        with ic2:
                            if st.button("🗑️", key=f"cat_del_{it['id']}"):
                                db.delete_catalog_item(it["id"])
                                st.rerun()
                    new_name = st.text_input(f"New {cat} name", key=f"newcat_{cat}_{animal_id}")
                    new_imgs = st.file_uploader(f"Photos for new {cat} item", key=f"newcatimg_{cat}_{animal_id}", accept_multiple_files=True)
                    if st.button(f"Add {cat} item", key=f"addcat_{cat}_{animal_id}"):
                        if new_name.strip():
                            paths = [save_upload(f, "catalog") for f in (new_imgs or [])]
                            db.add_catalog_item(cat, new_name, paths)
                            st.rerun()

            st.markdown("---")
            st.markdown("**Activity types**")
            for t in db.get_activity_types():
                tc1, tc2 = st.columns([4, 1])
                tc1.markdown(chip(t["name"], t["color"]), unsafe_allow_html=True)
                if not t["is_builtin"]:
                    if tc2.button("🗑️", key=f"type_del_{t['name']}"):
                        db.delete_activity_type(t["name"])
                        st.rerun()
            new_type_name = st.text_input("New type name", key=f"newtype_name_{animal_id}")
            new_type_color = st.color_picker("Color", value="#0EA5E9", key=f"newtype_color_{animal_id}")
            if st.button("Add type", key=f"addtype_{animal_id}"):
                if new_type_name.strip():
                    if db.add_activity_type(new_type_name, new_type_color):
                        st.rerun()
                    else:
                        st.error("That type already exists.")

            st.markdown("---")
            st.markdown("**Short-term med courses**")
            for m in db.get_short_term_meds():
                mc1, mc2 = st.columns([4, 1])
                mc1.write(f'{m["animal_name"]} — {m["drug"]} ({m["duration_days"]}d from {m["start"]})')
                if mc2.button("🗑️", key=f"st_del_{m['id']}"):
                    db.delete_short_term_med(m["id"])
                    st.rerun()
            st_animal = st.selectbox("Horse", [a["name"] for a in db.get_animals()], key=f"st_animal_{animal_id}")
            st_drug = st.text_input("Drug", key=f"st_drug_{animal_id}")
            st_start = st.date_input("Start", value=today_local(), key=f"st_start_{animal_id}")
            st_days = st.number_input("Duration (days)", min_value=1, value=14, key=f"st_days_{animal_id}")
            st_notes = st.text_input("Notes", key=f"st_notes_{animal_id}")
            if st.button("Add short-term med", key=f"st_add_{animal_id}"):
                if st_drug.strip():
                    aid = next(a["id"] for a in db.get_animals() if a["name"] == st_animal)
                    db.add_short_term_med(aid, st_drug, st_start.isoformat(), int(st_days), st_notes)
                    st.rerun()

            st.markdown("---")
            st.markdown("**Recurring medications**")
            for m in db.get_recurring_meds():
                rc1, rc2 = st.columns([4, 1])
                rc1.write(f'{m["animal_name"]} — {m["drug"]} (every {m["interval_days"]}d, anchor {m["anchor_date"]})')
                if rc2.button("🗑️", key=f"rc_del_{m['id']}"):
                    db.delete_recurring_med(m["id"])
                    st.rerun()
            rc_animal = st.selectbox("Horse", [a["name"] for a in db.get_animals()], key=f"rc_animal_{animal_id}")
            rc_drug = st.text_input("Drug", key=f"rc_drug_{animal_id}")
            rc_interval = st.number_input("Every N days", min_value=1, value=14, key=f"rc_interval_{animal_id}")
            rc_anchor = st.date_input("Anchor date", value=today_local(), key=f"rc_anchor_{animal_id}")
            rc_notes = st.text_input("Notes", key=f"rc_notes_{animal_id}")
            if st.button("Add recurring med", key=f"rc_add_{animal_id}"):
                if rc_drug.strip():
                    aid = next(a["id"] for a in db.get_animals() if a["name"] == rc_animal)
                    db.add_recurring_med(aid, rc_drug, int(rc_interval), rc_anchor.isoformat(), rc_notes)
                    st.rerun()

    # ---- Log ----
    with st.container(border=True):
        st.subheader("📝 Log")
        for e in db.get_entries(animal_id):
            render_entry_row(e, key_prefix="log")


# ---------------------------------------------------------------------------
# Dispatch
# ---------------------------------------------------------------------------
if st.session_state.view == "home":
    home_page()
else:
    horse_page(st.session_state.selected_animal)
