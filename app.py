import streamlit as st
import os
import uuid
from datetime import datetime, date, timedelta
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px

import db

st.set_page_config(page_title="Barn Home", page_icon="🐴", layout="centered")
db.init_db()
db.seed_if_empty()

TODAY = date.today().isoformat()

# ---------------------------------------------------------------------------
# Light CSS — horse colors show up as chip/badge backgrounds via inline style,
# this just cleans up Streamlit's default look a bit.
# ---------------------------------------------------------------------------
st.markdown("""
<style>
    .block-container { padding-top: 1.5rem; max-width: 780px; }
    div[data-testid="stVerticalBlockBorderWrapper"] { border-radius: 14px; }
    .chip { display:inline-block; padding: 3px 10px; border-radius: 999px; font-size: 0.75rem; font-weight: 600; color: white; }
    .badge { display:inline-block; padding: 2px 8px; border-radius: 6px; font-size: 0.7rem; font-weight: 700; color: white; margin-right: 4px; }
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


if st.session_state.role is None:
    login_screen()
    st.stop()


# ---------------------------------------------------------------------------
# Top bar
# ---------------------------------------------------------------------------
top_l, top_r = st.columns([3, 1])
with top_l:
    if st.session_state.view == "horse":
        if st.button("← Home"):
            st.session_state.view = "home"
            st.rerun()
    else:
        st.markdown("### 🐴 Barn Home")
with top_r:
    role_label = "Owner" if st.session_state.role == "owner" else "Staff"
    st.caption(f"Signed in: **{role_label}**")
    if st.button("Log out", key="logout"):
        st.session_state.role = None
        st.rerun()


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
            vdate = st.date_input("Date", value=date.today(), key="voice_date")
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
def home_page():
    # Staff whiteboard — first thing on the page, editable by anyone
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

    # Voice log
    voice_log_section()

    # Horse links
    with st.container(border=True):
        st.subheader("Horses")
        animals = db.get_animals()
        cols = st.columns(3)
        for i, a in enumerate(animals):
            with cols[i % 3]:
                st.markdown(
                    f'<div style="background:{a["color"]}; color:white; border-radius:10px; padding:10px; '
                    f'text-align:center; font-weight:700; margin-bottom:8px;">{a["name"]}</div>',
                    unsafe_allow_html=True,
                )
                if st.button("Open", key=f"open_{a['id']}", width='stretch'):
                    st.session_state.selected_animal = a["id"]
                    st.session_state.view = "horse"
                    st.rerun()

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

    # Weather & pasture
    with st.container(border=True):
        st.subheader("🌤️ Weather & Pasture")
        env = db.get_latest_env()
        if env:
            c1, c2 = st.columns(2)
            c1.metric("High Temp", f'{env["high_temp"]:.0f}°F')
            c2.metric("AQI", f'{env["aqi"]:.0f}')
        st.caption("Sample conditions for now — a live weather feed needs its own API integration.")
        note_key = "editing_pasture_note"
        pasture_note = db.get_setting("pasture_note", "")
        if not st.session_state.get(note_key):
            st.warning(pasture_note if pasture_note else "Nothing noted.")
            if st.button("✏️ Edit pasture note"):
                st.session_state[note_key] = True
                st.rerun()
        else:
            new_note = st.text_area("Pasture note", value=pasture_note, key="pasture_note_input")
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

    # Calendar — all horses
    with st.container(border=True):
        st.subheader("📅 Calendar — All Horses")
        all_entries = db.get_entries()
        if all_entries:
            df = pd.DataFrame(all_entries)
            df["date"] = pd.to_datetime(df["date"])
            counts = df.groupby([df["date"].dt.date, "animal_name"]).size().reset_index(name="count")
            picked_date = st.date_input("Jump to a date", value=date.today(), key="home_cal_date")
            day_entries = [e for e in all_entries if e["date"] == picked_date.isoformat()]
            if day_entries:
                for e in day_entries:
                    render_entry_row(e, show_animal=True, key_prefix="homecal")
            else:
                st.caption("Nothing logged this day.")
            with st.expander("This month's activity by horse"):
                month_df = df[(df["date"].dt.month == picked_date.month) & (df["date"].dt.year == picked_date.year)]
                if not month_df.empty:
                    fig = px.histogram(month_df, x=month_df["date"].dt.day, color="animal_name",
                                        labels={"x": "Day of month"})
                    fig.update_layout(height=280, margin=dict(l=10, r=10, t=10, b=10))
                    st.plotly_chart(fig, width='stretch')
                else:
                    st.caption("No entries this month.")
        else:
            st.caption("Nothing logged yet.")


# ---------------------------------------------------------------------------
# Horse page
# ---------------------------------------------------------------------------
def horse_page(animal_id):
    animal = db.get_animal(animal_id)
    if not animal:
        st.error("Horse not found.")
        return
    color = animal["color"]

    # Banner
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

    # ---- Quick Add ----
    with st.container(border=True):
        st.subheader("➕ Quick Add")
        all_animals = db.get_animals()
        names = [a["name"] for a in all_animals]
        types = [t["name"] for t in db.get_activity_types()]

        qa_animals = st.multiselect("Horses", names, default=[animal["name"]], key=f"qa_animals_{animal_id}")
        qa_dates = st.text_input(
            "Dates (comma-separated if more than one)",
            value=TODAY, key=f"qa_dates_{animal_id}",
            help="e.g. 2026-07-21, 2026-07-22",
        )
        qa_type = st.selectbox("Type", types, key=f"qa_type_{animal_id}")
        qa_details = st.text_area("What happened?", key=f"qa_details_{animal_id}", height=80)
        st.caption("💡 Tip: tap the mic on your phone's keyboard to dictate this.")

        qa_drug, qa_dose = "", ""
        if qa_type == "Treatment":
            catalog_meds = [c["name"] for c in db.get_catalog("Medication")]
            qa_drug = st.selectbox("Drug (starts a new Medication timeline band)", [""] + catalog_meds, key=f"qa_drug_{animal_id}")
            qa_dose = st.text_input("Dose", key=f"qa_dose_{animal_id}")

        qa_file = st.file_uploader("Attach a photo/video/file", key=f"qa_file_{animal_id}", type=None)

        if st.button("Save entry", key=f"qa_save_{animal_id}", type="primary"):
            if not qa_details.strip() or not qa_animals:
                st.error("Pick at least one horse and enter what happened.")
            else:
                attachment_path = save_upload(qa_file, "entries") if qa_file else ""
                dates_list = [d.strip() for d in qa_dates.split(",") if d.strip()]
                name_to_id = {a["name"]: a["id"] for a in all_animals}
                for nm in qa_animals:
                    for d_str in dates_list:
                        db.add_entry(name_to_id[nm], d_str, qa_type, qa_details, attachment=attachment_path or "", created_by=st.session_state.role)
                        if qa_type == "Treatment" and qa_drug and nm == animal["name"]:
                            db.change_medication(animal_id, qa_drug, qa_dose, d_str)
                st.success("Saved.")
                st.rerun()

    # ---- Feed & Medication Schedule ----
    with st.container(border=True):
        st.subheader("🥣 Feed & Medication Schedule")
        med_courses = db.get_med_courses(animal_id)
        feed_history = db.get_feed_history(animal_id)
        hay_batches = db.get_hay_batches(animal_id)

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
                feed_date = st.date_input("Effective date", value=date.today(), key=f"feed_date_{animal_id}")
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
                hay_date = st.date_input("Effective date", value=date.today(), key=f"hay_date_{animal_id}")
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

    # ---- Trend chart ----
    with st.container(border=True):
        st.subheader("📈 Trend")
        weight_logs = db.get_weight_logs(animal_id)
        insulin_logs = db.get_lab_results(animal_id, "Insulin")
        env_logs = db.get_env_logs()

        metric_options = ["Weight", "Insulin", "High Temp", "AQI"]
        chosen_metrics = st.multiselect("Compare", metric_options, default=["Weight"], key=f"trend_metrics_{animal_id}")
        band_options = ["Medication", "Feed", "Hay"]
        chosen_bands = st.multiselect("Bands", band_options, default=["Medication", "Hay"], key=f"trend_bands_{animal_id}")

        fig = go.Figure()
        if "Weight" in chosen_metrics and weight_logs:
            df = pd.DataFrame(weight_logs)
            fig.add_trace(go.Scatter(x=df["date"], y=df["weight"], name="Weight (lb)", mode="lines+markers", line=dict(color=color)))
        if "Insulin" in chosen_metrics and insulin_logs:
            df = pd.DataFrame(insulin_logs)
            fig.add_trace(go.Scatter(x=df["date"], y=df["value"], name="Insulin (uIU/mL)", mode="lines+markers", yaxis="y2", line=dict(color="#F43F5E")))
        if "High Temp" in chosen_metrics and env_logs:
            df = pd.DataFrame(env_logs)
            fig.add_trace(go.Scatter(x=df["date"], y=df["high_temp"], name="High Temp (°F)", mode="lines", yaxis="y3", line=dict(color="#F59E0B")))
        if "AQI" in chosen_metrics and env_logs:
            df = pd.DataFrame(env_logs)
            fig.add_trace(go.Scatter(x=df["date"], y=df["aqi"], name="AQI", mode="lines", yaxis="y4", line=dict(color="#8B5CF6")))

        band_defs = []
        if "Medication" in chosen_bands:
            band_defs.append((med_courses, "rgba(245,158,11,0.18)"))
        if "Feed" in chosen_bands:
            band_defs.append((feed_history, "rgba(75,85,99,0.14)"))
        if "Hay" in chosen_bands:
            band_defs.append((hay_batches, "rgba(34,197,94,0.18)"))
        for rows, fillcolor in band_defs:
            for r in rows:
                fig.add_vrect(x0=r["start"], x1=r["end"] or TODAY, fillcolor=fillcolor, line_width=0)

        fig.update_layout(
            height=380, margin=dict(l=10, r=10, t=10, b=10),
            xaxis=dict(rangeslider=dict(visible=True), type="date"),
            yaxis2=dict(overlaying="y", side="right", showgrid=False),
            yaxis3=dict(overlaying="y", side="right", showgrid=False, position=0.97),
            yaxis4=dict(overlaying="y", side="right", showgrid=False, position=0.94),
            legend=dict(orientation="h", y=-0.2),
        )
        st.plotly_chart(fig, width='stretch')

    # ---- Passport ----
    with st.container(border=True):
        st.subheader("🪪 Passport")
        edit_key = f"editing_passport_{animal_id}"
        if not st.session_state.get(edit_key):
            c1, c2, c3 = st.columns(3)
            c1.markdown(f"**Breed**\n\n{animal['breed'] or '_Not set_'}")
            c2.markdown(f"**DOB**\n\n{animal['dob'] or '_Not set_'}")
            c3.markdown(f"**Height**\n\n{animal['height'] or '_Not set_'}")
            c1.markdown(f"**Discipline**\n\n{animal['discipline'] or '_Not set_'}")
            c2.markdown(f"**Tack**\n\n{animal['tack'] or '_Not set_'}")
            c3.markdown(f"**Conditions**\n\n{animal['conditions'] or '_Not set_'}")
            st.markdown(f"**Remarks (standing notes)**\n\n{animal['remarks'] or '_Nothing noted._'}")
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
            remarks = st.text_area("Remarks", value=animal["remarks"], key=f"pp_remarks_{animal_id}")
            c1, c2 = st.columns(2)
            with c1:
                if st.button("Save Passport", key=f"pp_save_{animal_id}"):
                    db.update_animal_profile(animal_id, breed=breed, dob=dob, height=height,
                                              discipline=discipline, tack=tack, conditions=conditions, remarks=remarks)
                    st.session_state[edit_key] = False
                    st.rerun()
            with c2:
                if st.button("Cancel", key=f"pp_cancel_{animal_id}"):
                    st.session_state[edit_key] = False
                    st.rerun()

        st.markdown("---")
        st.markdown("**Tack**")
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

    # ---- Timeline ----
    with st.container(border=True):
        st.subheader("📊 Timeline")
        rows = []
        for r in med_courses:
            rows.append(dict(Task=f"Med: {r['lane']}", Start=r["start"], Finish=r["end"] or TODAY, Detail=r["detail"], Track="Medication"))
        for r in feed_history:
            rows.append(dict(Task=f"Feed: {r['lane']}", Start=r["start"], Finish=r["end"] or TODAY, Detail=r["detail"], Track="Feed"))
        for r in hay_batches:
            rows.append(dict(Task=f"Hay: {r['lane']}", Start=r["start"], Finish=r["end"] or TODAY, Detail=r["detail"], Track="Hay"))
        if rows:
            tdf = pd.DataFrame(rows)
            fig2 = px.timeline(tdf, x_start="Start", x_end="Finish", y="Task", color="Track", hover_data=["Detail"])
            fig2.update_yaxes(autorange="reversed")
            fig2.update_layout(height=260, margin=dict(l=10, r=10, t=10, b=10))
            st.plotly_chart(fig2, width='stretch')
        else:
            st.caption("Nothing on the timeline yet.")

    # ---- Calendar (this horse) ----
    with st.container(border=True):
        st.subheader("📅 Calendar")
        cal_date = st.date_input("Jump to a date", value=date.today(), key=f"cal_date_{animal_id}")
        day_entries = [e for e in db.get_entries(animal_id) if e["date"] == cal_date.isoformat()]
        if day_entries:
            for e in day_entries:
                render_entry_row(e, key_prefix="horsecal")
        else:
            st.caption("Nothing logged this day.")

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
            st_start = st.date_input("Start", value=date.today(), key=f"st_start_{animal_id}")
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
            rc_anchor = st.date_input("Anchor date", value=date.today(), key=f"rc_anchor_{animal_id}")
            rc_notes = st.text_input("Notes", key=f"rc_notes_{animal_id}")
            if st.button("Add recurring med", key=f"rc_add_{animal_id}"):
                if rc_drug.strip():
                    aid = next(a["id"] for a in db.get_animals() if a["name"] == rc_animal)
                    db.add_recurring_med(aid, rc_drug, int(rc_interval), rc_anchor.isoformat(), rc_notes)
                    st.rerun()

    # ---- AI Analysis ----
    with st.container(border=True):
        st.subheader("✨ What's driving this?")
        if st.button("Analyze trends", key=f"analyze_{animal_id}"):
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
