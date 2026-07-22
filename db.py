"""
Database layer for the Barn Management app.
SQLite via stdlib sqlite3 — one file, no server needed. Real persistence,
unlike the browser-storage prototype this replaces.
"""
import sqlite3
import os
import json
import hashlib
from datetime import date, datetime, timedelta
from contextlib import contextmanager

DB_PATH = os.path.join(os.path.dirname(__file__), "data", "barn.db")
UPLOADS_DIR = os.path.join(os.path.dirname(__file__), "uploads")
os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
os.makedirs(UPLOADS_DIR, exist_ok=True)


@contextmanager
def get_conn():
      conn = sqlite3.connect(DB_PATH)
      conn.row_factory = sqlite3.Row
      conn.execute("PRAGMA foreign_keys = ON")
      try:
                yield conn
                conn.commit()
finally:
        conn.close()


SCHEMA = """
CREATE TABLE IF NOT EXISTS animals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL,
            color TEXT NOT NULL,
                breed TEXT DEFAULT '',
                    dob TEXT DEFAULT '',
                        height TEXT DEFAULT '',
                            discipline TEXT DEFAULT '',
                                tack TEXT DEFAULT '',
                                    conditions TEXT DEFAULT '',
                                        remarks TEXT DEFAULT '',
                                            banner_note TEXT DEFAULT '',
                                                sort_order INTEGER DEFAULT 0
                                                );

                                                CREATE TABLE IF NOT EXISTS tack_items (
                                                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                                                        animal_id INTEGER NOT NULL REFERENCES animals(id) ON DELETE CASCADE,
                                                            name TEXT NOT NULL,
                                                                notes TEXT DEFAULT '',
                                                                    images TEXT DEFAULT '[]'
                                                                    );

                                                                    CREATE TABLE IF NOT EXISTS entries (
                                                                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                                                                            animal_id INTEGER NOT NULL REFERENCES animals(id) ON DELETE CASCADE,
                                                                                date TEXT NOT NULL,
                                                                                    type TEXT NOT NULL,
                                                                                        details TEXT NOT NULL,
                                                                                            severity TEXT DEFAULT 'N/A',
                                                                                                attachment TEXT DEFAULT '',
                                                                                                    created_by TEXT DEFAULT '',
                                                                                                        created_at TEXT DEFAULT (datetime('now'))
                                                                                                        );
                                                                                                        
                                                                                                        CREATE TABLE IF NOT EXISTS med_courses (
                                                                                                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                                                                                                                animal_id INTEGER NOT NULL REFERENCES animals(id) ON DELETE CASCADE,
                                                                                                                    lane TEXT NOT NULL,
                                                                                                                        detail TEXT DEFAULT '',
                                                                                                                            start TEXT NOT NULL,
                                                                                                                                end TEXT
                                                                                                                                );
                                                                                                                                
                                                                                                                                CREATE TABLE IF NOT EXISTS feed_history (
                                                                                                                                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                                                                                                                                        animal_id INTEGER NOT NULL REFERENCES animals(id) ON DELETE CASCADE,
                                                                                                                                            lane TEXT NOT NULL,
                                                                                                                                                detail TEXT DEFAULT '',
                                                                                                                                                    start TEXT NOT NULL,
                                                                                                                                                        end TEXT
                                                                                                                                                        );
                                                                                                                                                        
                                                                                                                                                        CREATE TABLE IF NOT EXISTS hay_batches (
                                                                                                                                                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                                                                                                                                                                animal_id INTEGER NOT NULL REFERENCES animals(id) ON DELETE CASCADE,
                                                                                                                                                                    lane TEXT NOT NULL,
                                                                                                                                                                        detail TEXT DEFAULT '',
                                                                                                                                                                            start TEXT NOT NULL,
                                                                                                                                                                                end TEXT
                                                                                                                                                                                );
                                                                                                                                                                                
                                                                                                                                                                                CREATE TABLE IF NOT EXISTS weight_logs (
                                                                                                                                                                                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                                                                                                                                                                                        animal_id INTEGER NOT NULL REFERENCES animals(id) ON DELETE CASCADE,
                                                                                                                                                                                            date TEXT NOT NULL,
                                                                                                                                                                                                weight REAL NOT NULL
                                                                                                                                                                                                );
                                                                                                                                                                                                
                                                                                                                                                                                                CREATE TABLE IF NOT EXISTS lab_results (
                                                                                                                                                                                                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                                                                                                                                                                                                        animal_id INTEGER NOT NULL REFERENCES animals(id) ON DELETE CASCADE,
                                                                                                                                                                                                            date TEXT NOT NULL,
                                                                                                                                                                                                                test TEXT NOT NULL,
                                                                                                                                                                                                                    value REAL NOT NULL,
                                                                                                                                                                                                                        unit TEXT DEFAULT ''
                                                                                                                                                                                                                        );
                                                                                                                                                                                                                        
                                                                                                                                                                                                                        CREATE TABLE IF NOT EXISTS env_logs (
                                                                                                                                                                                                                            date TEXT PRIMARY KEY,
                                                                                                                                                                                                                                high_temp REAL,
                                                                                                                                                                                                                                    aqi REAL
                                                                                                                                                                                                                                    );
                                                                                                                                                                                                                                    
                                                                                                                                                                                                                                    CREATE TABLE IF NOT EXISTS catalog_items (
                                                                                                                                                                                                                                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                                                                                                                                                                                                                                            category TEXT NOT NULL,
                                                                                                                                                                                                                                                name TEXT NOT NULL,
                                                                                                                                                                                                                                                    images TEXT DEFAULT '[]'
                                                                                                                                                                                                                                                    );
                                                                                                                                                                                                                                                    
                                                                                                                                                                                                                                                    CREATE TABLE IF NOT EXISTS activity_types (
                                                                                                                                                                                                                                                        name TEXT PRIMARY KEY,
                                                                                                                                                                                                                                                            color TEXT NOT NULL,
                                                                                                                                                                                                                                                                is_builtin INTEGER DEFAULT 0
                                                                                                                                                                                                                                                                );
                                                                                                                                                                                                                                                                
                                                                                                                                                                                                                                                                CREATE TABLE IF NOT EXISTS short_term_meds (
                                                                                                                                                                                                                                                                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                                                                                                                                                                                                                                                                        animal_id INTEGER NOT NULL REFERENCES animals(id) ON DELETE CASCADE,
                                                                                                                                                                                                                                                                            drug TEXT NOT NULL,
                                                                                                                                                                                                                                                                                start TEXT NOT NULL,
                                                                                                                                                                                                                                                                                    duration_days INTEGER NOT NULL,
                                                                                                                                                                                                                                                                                        notes TEXT DEFAULT ''
                                                                                                                                                                                                                                                                                        );
                                                                                                                                                                                                                                                                                        
                                                                                                                                                                                                                                                                                        CREATE TABLE IF NOT EXISTS recurring_meds (
                                                                                                                                                                                                                                                                                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                                                                                                                                                                                                                                                                                                animal_id INTEGER NOT NULL REFERENCES animals(id) ON DELETE CASCADE,
                                                                                                                                                                                                                                                                                                    drug TEXT NOT NULL,
                                                                                                                                                                                                                                                                                                        interval_days INTEGER NOT NULL,
                                                                                                                                                                                                                                                                                                            anchor_date TEXT NOT NULL,
                                                                                                                                                                                                                                                                                                                notes TEXT DEFAULT ''
                                                                                                                                                                                                                                                                                                                );
                                                                                                                                                                                                                                                                                                                
                                                                                                                                                                                                                                                                                                                CREATE TABLE IF NOT EXISTS settings (
                                                                                                                                                                                                                                                                                                                    key TEXT PRIMARY KEY,
                                                                                                                                                                                                                                                                                                                        value TEXT
                                                                                                                                                                                                                                                                                                                        );
                                                                                                                                                                                                                                                                                                                        """


def init_db():
      with get_conn() as conn:
                conn.executescript(SCHEMA)


def _hash(pw: str) -> str:
      return hashlib.sha256(pw.encode()).hexdigest()


def seed_if_empty():
      """Populate with the same starting data the prototype had, only on first run."""
      with get_conn() as conn:
                count = conn.execute("SELECT COUNT(*) c FROM animals").fetchone()["c"]
                if count > 0:
                              return

                roster = [("Mickey", "#3B82F6"), ("Avelin", "#F97316"), ("Dahlia", "#FB7185"), ("Qu", "#4B5563"), ("Stendahl", "#18181B"), ("Ulyssa", "#EC4899"), ("Linka", "#22C55E"), ("Tammy", "#8B5E34"), ("Hugo", "#8B5CF6")]
                for i, (name, color) in enumerate(roster):
                              conn.execute("INSERT INTO animals (name, color, sort_order) VALUES (?,?,?)", (name, color, i))

                mickey_id = conn.execute("SELECT id FROM animals WHERE name='Mickey'").fetchone()["id"]
                tammy_id = conn.execute("SELECT id FROM animals WHERE name='Tammy'").fetchone()["id"]
                ulyssa_id = conn.execute("SELECT id FROM animals WHERE name='Ulyssa'").fetchone()["id"]

          profile_sql = "UPDATE animals SET breed=?, dob=?, height=?, discipline=?, tack=?, conditions=?, remarks=?, banner_note=? WHERE id=?"
        profile_vals = ("Fjord", "2011-05-14", "14.1 hh", "Trail / Companion", "Wintec All-Purpose saddle, cob-size bridle", "PPID (Cushing's), Insulin Dysregulation", "Insulin-sensitive — avoid lush spring grass turnout. Watch for laminitis signs after any hay change.", "Monitoring insulin response to the hay batch switch — recheck labs early August.", mickey_id)
        conn.execute(profile_sql, profile_vals)

        entries = [(mickey_id, "2026-01-08", "Labs/Imaging/Vitals", "ACTH 201 pg/mL, Insulin 214 uIU/mL — confirms PPID + IR", "Severe"), (mickey_id, "2026-01-10", "Treatment", "Started Prascend 1 tab/day (pergolide)", "N/A"), (mickey_id, "2026-01-12", "Feed Change", "Switched to SafeChoice Special Care (NSC ~10%)", "N/A"), (mickey_id, "2026-02-15", "Symptom", "Slight improvement in coat, energy still low", "Mild"), (mickey_id, "2026-03-01", "Treatment", "Prascend increased to 1.5 tabs/day — insulin still elevated", "N/A"), (mickey_id, "2026-04-02", "Labs/Imaging/Vitals", "ACTH 142, Insulin 156 — trending down", "Moderate"), (mickey_id, "2026-05-20", "Feed Change", "New hay batch delivered — untested, higher visual leaf ratio", "N/A"), (mickey_id, "2026-06-01", "Labs/Imaging/Vitals", "ACTH 138, Insulin 205 — insulin bounced back up", "Moderate"), (mickey_id, "2026-06-10", "Feed Change", "Hay analysis back: ESC+starch 14 (above target <10)", "N/A"), (mickey_id, "2026-06-25", "Feed Change", "Switched back to prior low-NSC hay supplier batch", "N/A"), (mickey_id, "2026-07-15", "Labs/Imaging/Vitals", "ACTH 121, Insulin 118 — best values yet", "Mild")]
        conn.executemany("INSERT INTO entries (animal_id, date, type, details, severity) VALUES (?,?,?,?,?)", entries)

        weight_data = [("2026-01-08", 1120), ("2026-02-15", 1104), ("2026-03-01", 1098), ("2026-04-02", 1085), ("2026-05-20", 1080), ("2026-06-01", 1092), ("2026-06-25", 1088), ("2026-07-15", 1071)]
        for d, w in weight_data:
                      conn.execute("INSERT INTO weight_logs (animal_id, date, weight) VALUES (?,?,?)", (mickey_id, d, w))

        insulin_data = [("2026-01-08", 214), ("2026-04-02", 156), ("2026-06-01", 205), ("2026-07-15", 118)]
        for d, v in insulin_data:
                      conn.execute("INSERT INTO lab_results (animal_id, date, test, value, unit) VALUES (?,?,?,?,?)", (mickey_id, d, "Insulin", v, "uIU/mL"))

        conn.execute("INSERT INTO med_courses (animal_id, lane, detail, start, end) VALUES (?,?,?,?,?)", (mickey_id, "Prascend", "1 tab/day", "2026-01-10", "2026-03-01"))
        conn.execute("INSERT INTO med_courses (animal_id, lane, detail, start, end) VALUES (?,?,?,?,?)", (mickey_id, "Prascend", "1.5 tabs/day", "2026-03-01", None))

        conn.execute("INSERT INTO feed_history (animal_id, lane, detail, start, end) VALUES (?,?,?,?,?)", (mickey_id, "Grain", "SafeChoice Special Care — 3 lb AM/PM", "2026-01-12", None))

        hay_data = [("SafeChoice batch A (low NSC)", "2026-01-12", "2026-05-20"), ("Untested batch (ESC+starch 14)", "2026-05-20", "2026-06-25"), ("Prior low-NSC batch", "2026-06-25", None)]
        for lane_detail, s, e in hay_data:
                      conn.execute("INSERT INTO hay_batches (animal_id, lane, detail, start, end) VALUES (?,?,?,?,?)", (mickey_id, "Hay", lane_detail, s, e))

        env_data = [("2026-01-08", 18, 32), ("2026-02-15", 28, 40), ("2026-03-01", 38, 45), ("2026-04-02", 55, 38), ("2026-05-20", 72, 55), ("2026-06-01", 78, 62), ("2026-06-25", 88, 95), ("2026-07-15", 91, 110)]
        for d, t, a in env_data:
                      conn.execute("INSERT INTO env_logs (date, high_temp, aqi) VALUES (?,?,?)", (d, t, a))

        catalog = [("Feed", "SafeChoice Special Care"), ("Medication", "Prascend"), ("Hay", "SafeChoice batch A (low NSC)"), ("Hay", "Untested batch (ESC+starch 14)"), ("Hay", "Prior low-NSC batch")]
        for cat, name in catalog:
                      conn.execute("INSERT INTO catalog_items (category, name) VALUES (?,?)", (cat, name))

        base_types = [("Treatment", "#F43F5E"), ("Labs/Imaging/Vitals", "#3B82F6"), ("Symptom", "#F97316"), ("Illness", "#F97316"), ("Injury", "#F97316"), ("Vet", "#818CF8"), ("Vaccination", "#0EA5E9"), ("Deworming", "#0EA5E9"), ("Dentist", "#0EA5E9"), ("Farrier", "#F59E0B"), ("Bodywork", "#F59E0B"), ("Bath/Grooming", "#F59E0B"), ("Observation/Behavior", "#6B7280"), ("Feed Change", "#10B981"), ("General Note", "#6B7280")]
        for name, color in base_types:
                      conn.execute("INSERT INTO activity_types (name, color, is_builtin) VALUES (?,?,1)", (name, color))

        conn.execute("INSERT INTO short_term_meds (animal_id, drug, start, duration_days, notes) VALUES (?,?,?,?,?)", (ulyssa_id, "Citrazine", "2026-07-14", 14, "10 tabs BID"))
        conn.execute("INSERT INTO recurring_meds (animal_id, drug, interval_days, anchor_date, notes) VALUES (?,?,?,?,?)", (tammy_id, "Pergolide injection", 14, "2026-07-07", "IM injection"))

        pasture_note_text = "Current hay batch tested ESC+starch 14 (above the <10 target) — limit turnout for insulin-sensitive horses (Mickey, Linka) until the next batch is analyzed."
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?,?)", ("pasture_note", pasture_note_text))
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?,?)", ("staff_note", ""))
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?,?)", ("owner_password_hash", _hash("changeme")))
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?,?)", ("owner_password_set", "0"))


# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------

def get_setting(key, default=None):
      with get_conn() as conn:
                row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
                return row["value"] if row else default


def set_setting(key, value):
      with get_conn() as conn:
                conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?,?)", (key, value))


def check_owner_password(pw: str) -> bool:
      stored = get_setting("owner_password_hash")
    return stored == _hash(pw)


def set_owner_password(pw: str):
      set_setting("owner_password_hash", _hash(pw))
    set_setting("owner_password_set", "1")


def owner_password_is_default() -> bool:
      return get_setting("owner_password_set", "0") != "1"


# ---------------------------------------------------------------------------
# Animals
# ---------------------------------------------------------------------------

def get_animals():
      with get_conn() as conn:
                return [dict(r) for r in conn.execute("SELECT * FROM animals ORDER BY sort_order")]


def get_animal(animal_id):
      with get_conn() as conn:
                row = conn.execute("SELECT * FROM animals WHERE id=?", (animal_id,)).fetchone()
                return dict(row) if row else None


def get_animal_by_name(name):
      with get_conn() as conn:
                row = conn.execute("SELECT * FROM animals WHERE name=?", (name,)).fetchone()
                return dict(row) if row else None


def update_animal_profile(animal_id, **fields):
      if not fields:
                return
            cols = ", ".join(f"{k}=?" for k in fields)
    with get_conn() as conn:
              conn.execute(f"UPDATE animals SET {cols} WHERE id=?", (*fields.values(), animal_id))


def add_animal(name, color):
      with get_conn() as conn:
                max_order = conn.execute("SELECT COALESCE(MAX(sort_order),0) m FROM animals").fetchone()["m"]
                conn.execute("INSERT INTO animals (name, color, sort_order) VALUES (?,?,?)", (name, color, max_order + 1))


# ---------------------------------------------------------------------------
# Tack
# ---------------------------------------------------------------------------

def get_tack_items(animal_id):
      with get_conn() as conn:
                rows = conn.execute("SELECT * FROM tack_items WHERE animal_id=?", (animal_id,)).fetchall()
                out = []
                for r in rows:
                              d = dict(r)
                              d["images"] = json.loads(d["images"] or "[]")
                              out.append(d)
                          return out


def add_tack_item(animal_id, name, notes, image_paths):
      with get_conn() as conn:
                conn.execute("INSERT INTO tack_items (animal_id, name, notes, images) VALUES (?,?,?,?)", (animal_id, name, notes, json.dumps(image_paths)))


def delete_tack_item(tack_id):
      with get_conn() as conn:
                conn.execute("DELETE FROM tack_items WHERE id=?", (tack_id,))


# ---------------------------------------------------------------------------
# Entries (the Log)
# ---------------------------------------------------------------------------

def get_entries(animal_id=None):
      with get_conn() as conn:
                if animal_id:
                              base_sql = "SELECT e.*, a.name as animal_name, a.color as animal_color FROM entries e JOIN animals a ON a.id=e.animal_id WHERE e.animal_id=? ORDER BY e.date DESC, e.id DESC"
                              rows = conn.execute(base_sql, (animal_id,)).fetchall()
else:
            base_sql = "SELECT e.*, a.name as animal_name, a.color as animal_color FROM entries e JOIN animals a ON a.id=e.animal_id ORDER BY e.date DESC, e.id DESC"
            rows = conn.execute(base_sql).fetchall()
        return [dict(r) for r in rows]


def add_entry(animal_id, date_str, type_, details, severity="N/A", attachment="", created_by=""):
      with get_conn() as conn:
                sql = "INSERT INTO entries (animal_id, date, type, details, severity, attachment, created_by) VALUES (?,?,?,?,?,?,?)"
        conn.execute(sql, (animal_id, date_str, type_, details, severity, attachment, created_by))


def update_entry(entry_id, **fields):
      if not fields:
                return
    cols = ", ".join(f"{k}=?" for k in fields)
    with get_conn() as conn:
              conn.execute(f"UPDATE entries SET {cols} WHERE id=?", (*fields.values(), entry_id))


def delete_entry(entry_id):
      with get_conn() as conn:
                conn.execute("DELETE FROM entries WHERE id=?", (entry_id,))


def search_entries(query):
      q = f"%{query.lower()}%"
    with get_conn() as conn:
              sql = "SELECT e.*, a.name as animal_name, a.color as animal_color FROM entries e JOIN animals a ON a.id=e.animal_id WHERE lower(e.details) LIKE ? OR lower(e.type) LIKE ? OR lower(a.name) LIKE ? ORDER BY e.date DESC LIMIT 30"
        rows = conn.execute(sql, (q, q, q)).fetchall()
        return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Medication / Feed / Hay lanes (Timeline)
# ---------------------------------------------------------------------------

def _get_lanes(table, animal_id):
      with get_conn() as conn:
                rows = conn.execute(f"SELECT * FROM {table} WHERE animal_id=? ORDER BY start", (animal_id,)).fetchall()
        return [dict(r) for r in rows]


def get_med_courses(animal_id):
      return _get_lanes("med_courses", animal_id)


def get_feed_history(animal_id):
      return _get_lanes("feed_history", animal_id)


def get_hay_batches(animal_id):
      return _get_lanes("hay_batches", animal_id)


def _change_lane(table, animal_id, lane, detail, start_date):
      """Close any open row in this lane at start_date, then open a new one."""
    with get_conn() as conn:
              close_sql = f"UPDATE {table} SET end=? WHERE animal_id=? AND lane=? AND end IS NULL"
        conn.execute(close_sql, (start_date, animal_id, lane))
        open_sql = f"INSERT INTO {table} (animal_id, lane, detail, start, end) VALUES (?,?,?,?,NULL)"
        conn.execute(open_sql, (animal_id, lane, detail, start_date))


def change_medication(animal_id, drug, detail, start_date):
      _change_lane("med_courses", animal_id, drug, detail, start_date)


def change_feed(animal_id, lane, detail, start_date):
      _change_lane("feed_history", animal_id, lane, detail, start_date)


def change_hay(animal_id, lane, detail, start_date):
      _change_lane("hay_batches", animal_id, lane, detail, start_date)


# ---------------------------------------------------------------------------
# Weight / labs / environment
# ---------------------------------------------------------------------------

def get_weight_logs(animal_id):
      with get_conn() as conn:
                rows = conn.execute("SELECT * FROM weight_logs WHERE animal_id=? ORDER BY date", (animal_id,)).fetchall()
        return [dict(r) for r in rows]


def add_weight_log(animal_id, date_str, weight):
      with get_conn() as conn:
                conn.execute("INSERT INTO weight_logs (animal_id, date, weight) VALUES (?,?,?)", (animal_id, date_str, weight))


def get_lab_results(animal_id, test=None):
      with get_conn() as conn:
                if test:
                              rows = conn.execute("SELECT * FROM lab_results WHERE animal_id=? AND test=? ORDER BY date", (animal_id, test)).fetchall()
                              return [dict(r) for r in rows]
                          rows = conn.execute("SELECT * FROM lab_results WHERE animal_id=? ORDER BY date", (animal_id,)).fetchall()
        return [dict(r) for r in rows]


def add_lab_result(animal_id, date_str, test, value, unit=""):
      with get_conn() as conn:
                conn.execute("INSERT INTO lab_results (animal_id, date, test, value, unit) VALUES (?,?,?,?,?)", (animal_id, date_str, test, value, unit))


def get_env_logs():
      with get_conn() as conn:
                return [dict(r) for r in conn.execute("SELECT * FROM env_logs ORDER BY date").fetchall()]


def get_latest_env():
      with get_conn() as conn:
                row = conn.execute("SELECT * FROM env_logs ORDER BY date DESC LIMIT 1").fetchone()
        return dict(row) if row else None


# ---------------------------------------------------------------------------
# Catalog
# ---------------------------------------------------------------------------

def get_catalog(category=None):
      with get_conn() as conn:
                if category:
                              rows = conn.execute("SELECT * FROM catalog_items WHERE category=? ORDER BY name", (category,)).fetchall()
else:
            rows = conn.execute("SELECT * FROM catalog_items ORDER BY category, name").fetchall()
        out = []
        for r in rows:
                      d = dict(r)
                      d["images"] = json.loads(d["images"] or "[]")
                      out.append(d)
                  return out


def add_catalog_item(category, name, image_paths=None):
      with get_conn() as conn:
                conn.execute("INSERT INTO catalog_items (category, name, images) VALUES (?,?,?)", (category, name, json.dumps(image_paths or [])))


def update_catalog_item(item_id, category, name, image_paths):
      with get_conn() as conn:
                conn.execute("UPDATE catalog_items SET category=?, name=?, images=? WHERE id=?", (category, name, json.dumps(image_paths), item_id))


def delete_catalog_item(item_id):
      with get_conn() as conn:
                conn.execute("DELETE FROM catalog_items WHERE id=?", (item_id,))


# ---------------------------------------------------------------------------
# Activity types
# ---------------------------------------------------------------------------

def get_activity_types():
      with get_conn() as conn:
                return [dict(r) for r in conn.execute("SELECT * FROM activity_types ORDER BY is_builtin DESC, name").fetchall()]


def get_type_color(name):
      with get_conn() as conn:
                row = conn.execute("SELECT color FROM activity_types WHERE name=?", (name,)).fetchone()
        if row:
                      return row["color"]
                  fallback = conn.execute("SELECT color FROM activity_types WHERE name='General Note'").fetchone()
        return fallback["color"] if fallback else "#6B7280"


def add_activity_type(name, color):
      with get_conn() as conn:
                exists = conn.execute("SELECT 1 FROM activity_types WHERE name=?", (name,)).fetchone()
        if exists:
                      return False
                  conn.execute("INSERT INTO activity_types (name, color, is_builtin) VALUES (?,?,0)", (name, color))
        return True


def delete_activity_type(name):
      with get_conn() as conn:
                row = conn.execute("SELECT is_builtin FROM activity_types WHERE name=?", (name,)).fetchone()
        if row and row["is_builtin"]:
                      return False
                  conn.execute("DELETE FROM activity_types WHERE name=?", (name,))
        return True


# ---------------------------------------------------------------------------
# Short-term & recurring meds (Homepage "Meds Due")
# ---------------------------------------------------------------------------

def get_short_term_meds():
      with get_conn() as conn:
                sql = "SELECT s.*, a.name as animal_name, a.color as animal_color FROM short_term_meds s JOIN animals a ON a.id=s.animal_id"
        rows = conn.execute(sql).fetchall()
        return [dict(r) for r in rows]


def add_short_term_med(animal_id, drug, start_date, duration_days, notes=""):
      with get_conn() as conn:
                sql = "INSERT INTO short_term_meds (animal_id, drug, start, duration_days, notes) VALUES (?,?,?,?,?)"
        conn.execute(sql, (animal_id, drug, start_date, duration_days, notes))


def delete_short_term_med(med_id):
      with get_conn() as conn:
                conn.execute("DELETE FROM short_term_meds WHERE id=?", (med_id,))


def get_recurring_meds():
      with get_conn() as conn:
                sql = "SELECT r.*, a.name as animal_name, a.color as animal_color FROM recurring_meds r JOIN animals a ON a.id=r.animal_id"
        rows = conn.execute(sql).fetchall()
        return [dict(r) for r in rows]


def add_recurring_med(animal_id, drug, interval_days, anchor_date, notes=""):
      with get_conn() as conn:
                sql = "INSERT INTO recurring_meds (animal_id, drug, interval_days, anchor_date, notes) VALUES (?,?,?,?,?)"
        conn.execute(sql, (animal_id, drug, interval_days, anchor_date, notes))


def delete_recurring_med(med_id):
      with get_conn() as conn:
                conn.execute("DELETE FROM recurring_meds WHERE id=?", (med_id,))


def days_between(a, b):
      fa = datetime.strptime(a, "%Y-%m-%d").date()
    fb = datetime.strptime(b, "%Y-%m-%d").date()
    return (fb - fa).days


def active_short_term_meds(today_str):
      out = []
    for m in get_short_term_meds():
              started = days_between(m["start"], today_str)
        days_left = m["duration_days"] - started - 1
        if started >= 0 and days_left >= 0:
                      m["days_left"] = days_left
                      out.append(m)
              return out


def due_recurring_meds(today_str):
      out = []
    for m in get_recurring_meds():
              diff = days_between(m["anchor_date"], today_str)
        if diff >= 0 and diff % m["interval_days"] == 0:
                      out.append(m)
              return out
