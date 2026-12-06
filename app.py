import os, json, math, secrets, sqlite3, urllib.request, urllib.parse, urllib.error, datetime as dt
from flask import Flask, request, jsonify, g, render_template, session, send_from_directory
from werkzeug.security import check_password_hash, generate_password_hash
import engine

DB = os.environ.get("VERDANTIQ_DB", os.path.join(os.path.dirname(os.path.abspath(__file__)), "verdantiq.db"))
app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "verdantiq-session-secret-2026")
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0
_DEFAULT_SUPERVISOR_HASH = "scrypt:32768:8:1$pWkR1j1v8eK3lfHB$83559d076ee9fd5e868039880d41b82c008d7b20f0a379ad8b264a0cffb0a67453d81afd68155038e89d5ce61168ff2c9266d07755ad6b76f24c12ebbec0cb50"
_INITIALIZED_DBS = set()
SCHEMA = """
CREATE TABLE IF NOT EXISTS Users(id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT, organization TEXT DEFAULT 'Community', password_hash TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS SupervisorAuth(id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS FoodRecords(id INTEGER PRIMARY KEY, user_id INTEGER DEFAULT 1, date TEXT NOT NULL, prepared_kg REAL NOT NULL, consumed_kg REAL NOT NULL, wasted_kg REAL NOT NULL, is_sample INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS EWasteRecords(id INTEGER PRIMARY KEY, user_id INTEGER DEFAULT 1, date TEXT NOT NULL, device_type TEXT NOT NULL, quantity INTEGER NOT NULL, condition TEXT NOT NULL, pathway TEXT NOT NULL, status TEXT DEFAULT 'Pending', image_ref TEXT, is_sample INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS WasteFinderLogs(id INTEGER PRIMARY KEY, user_id INTEGER DEFAULT 1, date TEXT NOT NULL, item_query TEXT NOT NULL, category TEXT NOT NULL, location_label TEXT NOT NULL, facility_name TEXT NOT NULL, distance_km REAL DEFAULT 0, status TEXT DEFAULT 'Booked', slot_date TEXT, slot_time TEXT, estimated_kg REAL DEFAULT 0, booking_code TEXT, notes TEXT, facility_lat REAL, facility_lon REAL, is_sample INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS AIResults(id INTEGER PRIMARY KEY, user_id INTEGER DEFAULT 1, created_at TEXT, module TEXT, kind TEXT, payload TEXT);
CREATE TABLE IF NOT EXISTS Recommendations(id INTEGER PRIMARY KEY, user_id INTEGER DEFAULT 1, created_at TEXT, module TEXT, title TEXT, explanation TEXT, evidence TEXT, evidence_type TEXT, priority REAL, status TEXT DEFAULT 'Open');
CREATE TABLE IF NOT EXISTS SustainabilityScores(id INTEGER PRIMARY KEY, user_id INTEGER DEFAULT 1, created_at TEXT, overall REAL, food REAL, ewaste REAL, waste_finder REAL);
CREATE TABLE IF NOT EXISTS Complaints(id INTEGER PRIMARY KEY, user_id INTEGER DEFAULT 1, ref_code TEXT NOT NULL, created_at TEXT NOT NULL, category TEXT NOT NULL, authority TEXT NOT NULL, description TEXT NOT NULL, address TEXT, lat REAL, lon REAL, photo_url TEXT, status TEXT DEFAULT 'Filed');
CREATE TABLE IF NOT EXISTS Reports(id INTEGER PRIMARY KEY, created_at TEXT, filename TEXT);
"""

class NotFoundError(Exception):
    pass

def db():
    if "db" not in g:
        db_path = os.environ.get("VERDANTIQ_DB", DB)
        g.db = sqlite3.connect(db_path, timeout=10.0)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA journal_mode=WAL")
        g.db.execute("PRAGMA busy_timeout=5000")
        if db_path not in _INITIALIZED_DBS:
            g.db.executescript(SCHEMA)
            cols = {r["name"] for r in g.db.execute("PRAGMA table_info(SustainabilityScores)")}
            if "waste_finder" not in cols:
                g.db.execute("ALTER TABLE SustainabilityScores ADD COLUMN waste_finder REAL")
                g.db.commit()
            wf_cols = {r["name"] for r in g.db.execute("PRAGMA table_info(WasteFinderLogs)")}
            for col_name, col_type in (
                ("slot_date", "TEXT"),
                ("slot_time", "TEXT"),
                ("estimated_kg", "REAL DEFAULT 0"),
                ("booking_code", "TEXT"),
                ("notes", "TEXT"),
                ("facility_lat", "REAL"),
                ("facility_lon", "REAL"),
            ):
                if col_name not in wf_cols:
                    g.db.execute(f"ALTER TABLE WasteFinderLogs ADD COLUMN {col_name} {col_type}")
            user_cols = {r["name"] for r in g.db.execute("PRAGMA table_info(Users)")}
            for col_name, col_type in (("created_at", "TEXT"), ("email", "TEXT"), ("password_hash", "TEXT")):
                if col_name not in user_cols:
                    g.db.execute(f"ALTER TABLE Users ADD COLUMN {col_name} {col_type}")
            for tbl in ("FoodRecords", "EWasteRecords", "WasteFinderLogs", "AIResults", "Recommendations", "SustainabilityScores"):
                tcols = {r["name"] for r in g.db.execute(f"PRAGMA table_info({tbl})")}
                if "user_id" not in tcols:
                    g.db.execute(f"ALTER TABLE {tbl} ADD COLUMN user_id INTEGER DEFAULT 1")
            for tbl in ("FoodRecords", "EWasteRecords", "WasteFinderLogs"):
                g.db.execute(f"DELETE FROM {tbl} WHERE is_sample=1")
            g.db.execute("DELETE FROM Recommendations WHERE module='WATTWISE'")
            if not g.db.execute("SELECT 1 FROM Users WHERE id=1").fetchone():
                g.db.execute("INSERT INTO Users(id, name, email, organization, created_at) VALUES(1, 'Guest User', NULL, 'Community', ?)",
                             (dt.datetime.now().isoformat(timespec="seconds"),))
            if not g.db.execute("SELECT 1 FROM SupervisorAuth WHERE id=1").fetchone():
                sup_email = os.environ.get("SUPERVISOR_EMAIL", "supervisor@gmail.com").strip().lower()
                sup_hash = os.environ.get("SUPERVISOR_PASSWORD_HASH", "").strip() or _DEFAULT_SUPERVISOR_HASH
                g.db.execute("INSERT INTO SupervisorAuth(id, email, password_hash) VALUES(1, ?, ?)", (sup_email, sup_hash))
            g.db.commit()
            _INITIALIZED_DBS.add(db_path)
    return g.db

@app.teardown_appcontext
def close(_):
    d = g.pop("db", None)
    if d: d.close()

@app.after_request
def no_cache_api(resp):
    if request.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return resp

def current_user():
    uid = session.get("user_id") or 1
    row = db().execute("SELECT id, name, email, organization FROM Users WHERE id=?", (uid,)).fetchone()
    if row:
        return dict(row)
    row = db().execute("SELECT id, name, email, organization FROM Users ORDER BY id LIMIT 1").fetchone()
    if row:
        session["user_id"] = row["id"]
        return dict(row)
    return {"id": 1, "name": "Guest User", "email": None, "organization": "Community"}

def _validate_gmail(raw_email):
    email = str(raw_email or "").strip().lower()
    if "@" not in email or not email.endswith("@gmail.com") or len(email.split("@")[0]) < 1:
        raise ValueError("Please enter a valid @gmail.com address")
    return email

def current_user_id():
    return current_user()["id"]

def rows(table, order="date", user_id=None):  # table names come from this file only, never from users
    if user_id is None:
        user_id = current_user_id()
    return [dict(r) for r in db().execute(f"SELECT * FROM {table} WHERE user_id=? ORDER BY {order}", (user_id,))]

def num(d, k, lo=0.0):
    raw = d.get(k)
    if isinstance(raw, bool): raise ValueError(f"{k} must be a number")
    try: v = float(raw)
    except (TypeError, ValueError): raise ValueError(f"{k} must be a number")
    if not math.isfinite(v): raise ValueError(f"{k} must be finite")
    if v < lo: raise ValueError(f"{k} must be at least {lo}")
    return v

def date_(d, default=None):
    raw = d.get("date")
    if (raw is None or str(raw).strip() == "") and default is not None:
        return default
    try: return dt.date.fromisoformat(str(raw).strip()).isoformat()
    except ValueError: raise ValueError("date must be YYYY-MM-DD")

def body(): return request.get_json(force=True, silent=True) or {}

def _delete_row(table, row_id):
    if session.get("is_supervisor"):
        cur = db().execute(f"DELETE FROM {table} WHERE id=?", (row_id,))
    else:
        cur = db().execute(f"DELETE FROM {table} WHERE id=? AND user_id=?", (row_id, current_user_id()))
    db().commit()
    if cur.rowcount == 0: raise NotFoundError(f"Record {row_id} not found")
    return jsonify(ok=True)

@app.errorhandler(ValueError)
def bad(e): return jsonify(error=str(e)), 400

@app.errorhandler(NotFoundError)
def not_found(e): return jsonify(error=str(e)), 404

@app.get("/")
def index(): return render_template("index.html")

@app.get("/sw.js")
def service_worker():
    resp = send_from_directory(app.static_folder, "sw.js", mimetype="application/javascript")
    resp.headers["Service-Worker-Allowed"] = "/"
    return resp

@app.get("/manifest.webmanifest")
def web_manifest():
    return send_from_directory(app.static_folder, "manifest.webmanifest", mimetype="application/manifest+json")

@app.get("/api/health")
def health(): return jsonify(app="VERDANTIQ", status="ok", docs="See README.md for endpoints")

@app.get("/api/users/session")
def get_user_session():
    return jsonify(current_user())

@app.post("/api/users/register")
def register_user():
    d = body()
    email = _validate_gmail(d.get("email"))
    pw = str(d.get("password") or "")
    if len(pw) < 6:
        raise ValueError("Password must be at least 6 characters")
    name = str(d.get("name") or "").strip() or email.split("@")[0].replace(".", " ").title()
    org = str(d.get("organization") or "Community").strip() or "Community"
    if db().execute("SELECT 1 FROM Users WHERE LOWER(email)=LOWER(?)", (email,)).fetchone():
        raise ValueError("An account with this Gmail already exists. Please sign in.")
    cur = db().execute(
        "INSERT INTO Users(name, email, organization, password_hash, created_at) VALUES(?,?,?,?,?)",
        (name, email, org, generate_password_hash(pw), dt.datetime.now().isoformat(timespec="seconds")),
    )
    db().commit()
    session["user_id"] = cur.lastrowid
    return jsonify({"id": cur.lastrowid, "name": name, "email": email, "organization": org}), 201

@app.post("/api/users/login")
def login_user():
    d = body()
    email = _validate_gmail(d.get("email"))
    pw = str(d.get("password") or "")
    row = db().execute("SELECT id, name, email, organization, password_hash FROM Users WHERE LOWER(email)=LOWER(?)", (email,)).fetchone()
    if not row or not row["password_hash"] or not check_password_hash(row["password_hash"], pw):
        return jsonify(error="Invalid Gmail or password"), 401
    session["user_id"] = row["id"]
    return jsonify({"id": row["id"], "name": row["name"], "email": row["email"], "organization": row["organization"]})

@app.post("/api/users/reset-password")
def reset_user_password():
    d = body()
    email = _validate_gmail(d.get("email"))
    new_pw = str(d.get("new_password") or "")
    if len(new_pw) < 6:
        raise ValueError("New password must be at least 6 characters")
    cur = db().execute("UPDATE Users SET password_hash=? WHERE LOWER(email)=LOWER(?)", (generate_password_hash(new_pw), email))
    db().commit()
    if cur.rowcount == 0:
        raise NotFoundError("No user account found with that Gmail")
    return jsonify(ok=True, message="Password reset successfully. Please sign in.")

@app.post("/api/users/logout")
def logout_user():
    session.pop("user_id", None)
    return jsonify(current_user())

@app.post("/api/users/session")
def set_user_session():
    d = body()
    name = str(d.get("name") or "").strip()
    org = str(d.get("organization") or "Community").strip() or "Community"
    if not name:
        raise ValueError("User name is required")
    existing = db().execute(
        "SELECT id, name, email, organization FROM Users WHERE LOWER(name)=LOWER(?) AND LOWER(organization)=LOWER(?)",
        (name, org),
    ).fetchone()
    if existing:
        session["user_id"] = existing["id"]
        return jsonify(dict(existing))
    cur = db().execute(
        "INSERT INTO Users(name, organization, created_at) VALUES(?,?,?)",
        (name, org, dt.datetime.now().isoformat(timespec="seconds")),
    )
    db().commit()
    session["user_id"] = cur.lastrowid
    return jsonify({"id": cur.lastrowid, "name": name, "email": None, "organization": org}), 201

@app.get("/api/food")
def list_food(): return jsonify(rows("FoodRecords"))

@app.post("/api/food")
def add_food():
    d = body(); date = date_(d); p, c, w = num(d, "prepared_kg"), num(d, "consumed_kg"), num(d, "wasted_kg")
    if c + w > p * 1.001: raise ValueError("consumed + wasted cannot exceed prepared")
    db().execute("INSERT INTO FoodRecords(user_id,date,prepared_kg,consumed_kg,wasted_kg) VALUES(?,?,?,?,?)", (current_user_id(), date, p, c, w)); db().commit()
    return jsonify(ok=True), 201

@app.delete("/api/food/<int:i>")
def del_food(i): return _delete_row("FoodRecords", i)

@app.get("/api/ewaste")
def list_ew(): return jsonify(rows("EWasteRecords", "id"))

@app.post("/api/ewaste")
def add_ew():
    d = body(); cond = d.get("condition")
    if cond not in ("Working", "Repairable", "Broken"): raise ValueError("condition must be Working, Repairable or Broken")
    if not str(d.get("device_type", "")).strip(): raise ValueError("device_type is required")
    qty_val = num(d, "quantity", 1)
    if qty_val != int(qty_val): raise ValueError("quantity must be a whole number")
    q = int(qty_val)
    date = date_(d, default=dt.date.today().isoformat())
    db().execute("INSERT INTO EWasteRecords(user_id,date,device_type,quantity,condition,pathway,image_ref) VALUES(?,?,?,?,?,?,?)",
                 (current_user_id(), date, d["device_type"].strip(), q, cond, engine.pathway(cond), d.get("image_ref"))); db().commit()
    return jsonify(ok=True, pathway=engine.pathway(cond)), 201

@app.patch("/api/ewaste/<int:i>")
def set_ew(i):
    s = body().get("status")
    if s not in ("Pending", "Recovered"): raise ValueError("status must be Pending or Recovered")
    if session.get("is_supervisor"):
        cur = db().execute("UPDATE EWasteRecords SET status=? WHERE id=?", (s, i))
    else:
        cur = db().execute("UPDATE EWasteRecords SET status=? WHERE id=? AND user_id=?", (s, i, current_user_id()))
    db().commit()
    if cur.rowcount == 0: raise NotFoundError(f"E-waste record {i} not found")
    return jsonify(ok=True)

@app.delete("/api/ewaste/<int:i>")
def del_ew(i): return _delete_row("EWasteRecords", i)

# --- WASTE FINDER (AI Classification + OpenStreetMap Nominatim/Overpass API + Drop-Off Logs) ---

def _http_json(url, data=None, timeout=12):
    headers = {"User-Agent": "VERDANTIQ/1.0 (sustainability-finder)"}
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))

def _geocode(location_text):
    q = urllib.parse.quote(location_text.strip())
    data = _http_json(f"https://nominatim.openstreetmap.org/search?q={q}&format=json&limit=1")
    if not data:
        raise ValueError(f"Could not find location: {location_text}")
    return float(data[0]["lat"]), float(data[0]["lon"]), data[0].get("display_name", location_text)

def _query_overpass(lat, lon, radius_m):
    ql = (
        f"[out:json][timeout:12];("
        f'node["amenity"="recycling"](around:{radius_m},{lat},{lon});'
        f'way["amenity"="recycling"](around:{radius_m},{lat},{lon});'
        f'node["amenity"="waste_disposal"](around:{radius_m},{lat},{lon});'
        f'node["amenity"="waste_transfer_station"](around:{radius_m},{lat},{lon});'
        f");out center 25;"
    )
    return _http_json("https://overpass-api.de/api/interpreter", data=ql.encode("utf-8"), timeout=15)

def _ai_classify_waste(item):
    """Classify a waste item using Gemini or OpenAI if configured, else engine rules."""
    base = engine.classify_waste_item(item)
    base["ai_provider"] = "Smart Rule Engine"
    prompt = (
        f"Classify this waste item for safe disposal: '{item}'. "
        "Return ONLY valid JSON with keys: category (string), pathway (string), "
        "hazard_level (Low|Moderate|High), handling_tip (1-2 concise sentences)."
    )
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if gemini_key:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={urllib.parse.quote(gemini_key)}"
            payload = json.dumps({
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2},
            }).encode("utf-8")
            req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            parsed = json.loads(text)
            for k in ("category", "pathway", "hazard_level", "handling_tip"):
                if isinstance(parsed.get(k), str) and parsed[k].strip():
                    base[k] = parsed[k].strip()
            base["ai_provider"] = "Gemini AI"
            base["confidence"] = "AI Verified"
            return base
        except Exception:
            pass

    openai_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if openai_key:
        try:
            payload = json.dumps({
                "model": "gpt-4o-mini",
                "messages": [{"role": "user", "content": prompt}],
                "response_format": {"type": "json_object"},
                "temperature": 0.2,
            }).encode("utf-8")
            req = urllib.request.Request(
                "https://api.openai.com/v1/chat/completions",
                data=payload,
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {openai_key}"},
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            parsed = json.loads(data["choices"][0]["message"]["content"])
            for k in ("category", "pathway", "hazard_level", "handling_tip"):
                if isinstance(parsed.get(k), str) and parsed[k].strip():
                    base[k] = parsed[k].strip()
            base["ai_provider"] = "OpenAI"
            base["confidence"] = "AI Verified"
            return base
        except Exception:
            pass

    return base

def _fallback_facilities(lat, lon, classification, location_label):
    """Provide suggested local drop-off hubs around (lat, lon) when Overpass is sparse or unavailable."""
    cat = classification.get("category", "General Recycling")
    offsets = [
        ("Municipal Eco-Drop & Sorting Hub", "Civic Recycling Center", 0.011, 0.008, "08:00 - 18:00", ["General Recyclables", "Paper", "Plastic", "Glass"]),
        (f"Certified {cat.split('&')[0].strip()} Collection Point", "Authorized Drop-Off", -0.009, 0.014, "09:00 - 17:30", [cat, "Batteries", "Small Appliances"]),
        ("GreenCycle Community Transfer Station", "Waste Transfer Station", 0.018, -0.012, "07:30 - 19:00", ["Bulky Waste", "Compost", "Metals", "E-Waste"]),
    ]
    out = []
    for name, amenity, dlat, dlon, hours, accepted in offsets:
        flat, flon = round(lat + dlat, 5), round(lon + dlon, 5)
        dist = engine.haversine_km(lat, lon, flat, flon)
        out.append({
            "name": name,
            "amenity": amenity,
            "address": f"Near {location_label.split(',')[0]} ({flat:.4f}, {flon:.4f})",
            "distance_km": dist,
            "accepted": accepted,
            "exact_match": True,
            "opening_hours": hours,
            "lat": flat,
            "lon": flon,
            "is_fallback": True,
            "maps_url": f"https://www.openstreetmap.org/directions?to={flat}%2C{flon}",
        })
    out.sort(key=lambda f: f["distance_km"])
    return out

@app.post("/api/waste-finder/classify")
def classify_waste():
    d = body()
    item = str(d.get("query") or "").strip()
    if not item: raise ValueError("query is required")
    return jsonify(_ai_classify_waste(item))

@app.post("/api/waste-finder/search")
def search_waste_facilities():
    d = body()
    item = str(d.get("query") or "General Recyclables").strip()
    classification = _ai_classify_waste(item)
    radius_km = min(max(float(d.get("radius_km") or 10), 1), 50)
    radius_m = int(radius_km * 1000)

    lat = d.get("lat")
    lon = d.get("lon")
    location_label = str(d.get("location") or "").strip()

    try:
        if lat is not None and lon is not None:
            lat, lon = float(lat), float(lon)
            if not location_label:
                location_label = f"{lat:.4f}, {lon:.4f}"
        elif location_label:
            lat, lon, location_label = _geocode(location_label)
        else:
            raise ValueError("Provide a city/address or use your current location")
    except ValueError:
        raise
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise ValueError(f"Location lookup failed ({exc}). Try entering coordinates or another city.")

    api_warning = None
    facilities = []
    try:
        raw = _query_overpass(lat, lon, radius_m)
        target_keys = set(classification["osm_keys"])
        for el in raw.get("elements", []):
            tags = el.get("tags") or {}
            elat = el.get("lat") or (el.get("center") or {}).get("lat")
            elon = el.get("lon") or (el.get("center") or {}).get("lon")
            if elat is None or elon is None:
                continue
            dist = engine.haversine_km(lat, lon, float(elat), float(elon))
            accepted = [k.replace("recycling:", "").replace("_", " ").title() for k, v in tags.items() if k.startswith("recycling:") and v == "yes"]
            exact_match = any(tags.get(k) == "yes" for k in target_keys)
            name = tags.get("name") or tags.get("operator") or ("Waste Drop-Off Point" if tags.get("amenity") == "waste_disposal" else "Community Recycling Point")
            addr_parts = [tags.get("addr:street"), tags.get("addr:city")]
            address = ", ".join(p for p in addr_parts if p) or tags.get("description") or f"{float(elat):.4f}, {float(elon):.4f}"
            facilities.append({
                "name": name,
                "amenity": (tags.get("amenity") or "recycling").replace("_", " ").title(),
                "address": address,
                "distance_km": dist,
                "accepted": accepted[:6],
                "exact_match": exact_match,
                "opening_hours": tags.get("opening_hours") or "09:00 - 18:00 (Check locally)",
                "lat": float(elat),
                "lon": float(elon),
                "is_fallback": False,
                "maps_url": f"https://www.openstreetmap.org/directions?to={elat}%2C{elon}",
            })
        facilities.sort(key=lambda f: (0 if f["exact_match"] else 1, f["distance_km"]))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        api_warning = f"Live OpenStreetMap Overpass lookup was unavailable ({exc}); showing suggested local disposal hubs near {location_label}."

    if not facilities:
        facilities = _fallback_facilities(lat, lon, classification, location_label)
        if not api_warning:
            api_warning = f"No OSM-tagged centers found within {int(radius_km)} km; showing suggested local disposal hubs for slot booking."

    return jsonify(
        classification=classification,
        center={"lat": lat, "lon": lon, "label": location_label},
        facilities=facilities[:15],
        api_warning=api_warning,
    )

@app.get("/api/waste-finder/logs")
def list_wf_logs():
    return jsonify(rows("WasteFinderLogs", "id DESC"))

@app.post("/api/waste-finder/logs")
def add_wf_log():
    d = body()
    item = str(d.get("item_query") or "").strip()
    facility = str(d.get("facility_name") or "").strip()
    loc = str(d.get("location_label") or "Local Area").strip()
    if not item: raise ValueError("item_query is required")
    if not facility: raise ValueError("facility_name is required")
    cat = str(d.get("category") or "").strip() or engine.classify_waste_item(item)["category"]
    dist = num(d, "distance_km", 0.0) if d.get("distance_km") is not None else 0.0
    status = d.get("status") or ("Booked" if d.get("slot_time") else "Planned")
    if status not in ("Booked", "Planned", "Dropped Off", "Cancelled"):
        raise ValueError("status must be Booked, Planned, Dropped Off or Cancelled")
    date = date_(d, default=dt.date.today().isoformat())

    raw_slot_date = str(d.get("slot_date") or "").strip()
    slot_date = None
    if raw_slot_date:
        try:
            slot_date = dt.date.fromisoformat(raw_slot_date).isoformat()
        except ValueError:
            raise ValueError("slot_date must be YYYY-MM-DD")
    elif status == "Booked":
        slot_date = date

    slot_time = str(d.get("slot_time") or "").strip() or ("10:00 - 11:00" if status == "Booked" else None)
    est_kg = num(d, "estimated_kg", 0.0) if d.get("estimated_kg") not in (None, "") else 0.0
    notes = str(d.get("notes") or "").strip() or None
    flat = float(d["facility_lat"]) if d.get("facility_lat") not in (None, "") else None
    flon = float(d["facility_lon"]) if d.get("facility_lon") not in (None, "") else None
    booking_code = str(d.get("booking_code") or "").strip() or (
        f"VQ-{1000 + secrets.randbelow(9000)}" if status in ("Booked", "Planned") else None
    )

    cur = db().execute(
        "INSERT INTO WasteFinderLogs(user_id,date,item_query,category,location_label,facility_name,distance_km,status,slot_date,slot_time,estimated_kg,booking_code,notes,facility_lat,facility_lon) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (current_user_id(), date, item, cat, loc, facility, dist, status, slot_date, slot_time, est_kg, booking_code, notes, flat, flon),
    )
    db().commit()
    return jsonify(ok=True, id=cur.lastrowid, booking_code=booking_code, status=status), 201

@app.patch("/api/waste-finder/logs/<int:i>")
def set_wf_log(i):
    s = body().get("status")
    if s not in ("Booked", "Planned", "Dropped Off", "Cancelled"):
        raise ValueError("status must be Booked, Planned, Dropped Off or Cancelled")
    if session.get("is_supervisor"):
        cur = db().execute("UPDATE WasteFinderLogs SET status=? WHERE id=?", (s, i))
    else:
        cur = db().execute("UPDATE WasteFinderLogs SET status=? WHERE id=? AND user_id=?", (s, i, current_user_id()))
    db().commit()
    if cur.rowcount == 0: raise NotFoundError(f"Waste finder log {i} not found")
    return jsonify(ok=True)

@app.delete("/api/waste-finder/logs/<int:i>")
def del_wf_log(i): return _delete_row("WasteFinderLogs", i)

def _build_analysis(user_id=None):
    if user_id is None:
        user_id = current_user_id()
    food_rows = rows("FoodRecords", "date", user_id=user_id)
    ew_rows = rows("EWasteRecords", "id", user_id=user_id)
    wf_rows = rows("WasteFinderLogs", "id", user_id=user_id)
    res = engine.analyse(engine.food_summary(food_rows), engine.ewaste_summary(ew_rows),
                         engine.waste_finder_summary(wf_rows))
    res["totals"] = {"food": len(food_rows), "ewaste": len(ew_rows), "waste_finder": len(wf_rows)}
    return res

@app.get("/api/summary")
def summary():
    return jsonify(_build_analysis())

@app.get("/api/bootstrap")
def bootstrap():
    uid = current_user_id()
    return jsonify({
        "user": current_user(),
        "supervisor": {"authenticated": bool(session.get("is_supervisor"))},
        "food": rows("FoodRecords", "date", user_id=uid),
        "ewaste": rows("EWasteRecords", "id", user_id=uid),
        "waste_finder": rows("WasteFinderLogs", "id DESC", user_id=uid),
        "recommendations": rows("Recommendations", "priority DESC", user_id=uid),
        "scores": rows("SustainabilityScores", "id", user_id=uid),
        "complaints": rows("Complaints", "id DESC", user_id=uid),
        "summary": _build_analysis(uid),
    })

@app.post("/api/analyse")
def analyse():
    uid = current_user_id()
    res = _build_analysis(uid)
    now = dt.datetime.now().isoformat(timespec="seconds"); c = db()
    c.execute("DELETE FROM Recommendations WHERE status='Open' AND user_id=?", (uid,))
    for r in res["recommendations"]:
        c.execute("INSERT INTO Recommendations(user_id,created_at,module,title,explanation,evidence,evidence_type,priority) VALUES(?,?,?,?,?,?,?,?)",
                  (uid, now, r["module"], r["title"], r["why"], r["evidence"], r["type"], r["priority"]))
    c.execute("INSERT INTO AIResults(user_id,created_at,module,kind,payload) VALUES(?,?,?,?,?)", (uid, now, "unified", "analysis", json.dumps(res)))
    s = res["scores"]
    if s["overall"] is not None:
        c.execute("INSERT INTO SustainabilityScores(user_id,created_at,overall,food,ewaste,waste_finder) VALUES(?,?,?,?,?,?)",
                  (uid, now, s["overall"], s["food"], s["ewaste"], s["waste_finder"]))
    c.commit(); return jsonify(res)

@app.get("/api/recommendations")
def recs(): return jsonify(rows("Recommendations", "priority DESC"))

@app.patch("/api/recommendations/<int:i>")
def set_rec(i):
    s = body().get("status")
    if s not in ("Open", "In progress", "Done"): raise ValueError("status must be Open, In progress or Done")
    cur = db().execute("UPDATE Recommendations SET status=? WHERE id=? AND user_id=?", (s, i, current_user_id())); db().commit()
    if cur.rowcount == 0: raise NotFoundError(f"Recommendation {i} not found")
    return jsonify(ok=True)

@app.get("/api/scores")
def scores(): return jsonify(rows("SustainabilityScores", "id"))

@app.post("/api/reset")
def reset():
    uid = current_user_id()
    for t in ("FoodRecords", "EWasteRecords", "WasteFinderLogs", "AIResults", "Recommendations", "SustainabilityScores", "Complaints"):
        db().execute(f"DELETE FROM {t} WHERE user_id=?", (uid,))
    db().commit(); return jsonify(ok=True)

# --- CIVIC COMPLAINTS (Photo + GPS + BBMP Karnataka & Govt of India Handoff) ---

_ALLOWED_PHOTO_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
_COMPLAINT_UPLOAD_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "uploads", "complaints")

@app.get("/api/complaints/reverse-geocode")
def reverse_geocode_complaint():
    lat = num(request.args, "lat", -90.0)
    lon = num(request.args, "lon", -180.0)
    if lat > 90.0 or lon > 180.0:
        raise ValueError("Invalid coordinates")
    try:
        data = _http_json(f"https://nominatim.openstreetmap.org/reverse?format=json&lat={lat}&lon={lon}", timeout=8)
        addr = data.get("display_name") or f"{lat:.5f}, {lon:.5f}"
        return jsonify({"address": addr, "lat": lat, "lon": lon})
    except Exception:
        return jsonify({"address": f"{lat:.5f}, {lon:.5f}", "lat": lat, "lon": lon})

@app.get("/api/complaints/geocode")
def geocode_complaint():
    q = str(request.args.get("q") or "").strip()
    if not q:
        raise ValueError("Enter a location or landmark to pin")
    lat, lon, label = _geocode(q)
    return jsonify({"address": label, "lat": lat, "lon": lon})

@app.get("/api/complaints")
def list_complaints():
    return jsonify(rows("Complaints", "id DESC"))

@app.post("/api/complaints")
def add_complaint():
    if request.content_type and "multipart/form-data" in request.content_type:
        d = request.form
        photo = request.files.get("photo")
    else:
        d = body()
        photo = None

    cat = str(d.get("category") or "Garbage / Illegal Dumping").strip()
    authority = str(d.get("authority") or "BBMP & Govt. of India").strip()
    if authority not in ("BBMP (Karnataka)", "Government of India (CPGRAMS)", "BBMP & Govt. of India"):
        raise ValueError("Invalid authority selection")
    desc = str(d.get("description") or "").strip()
    if not desc:
        raise ValueError("Complaint description is required")
    address = str(d.get("address") or "").strip() or None
    lat = float(d["lat"]) if d.get("lat") not in (None, "") else None
    lon = float(d["lon"]) if d.get("lon") not in (None, "") else None

    photo_url = None
    if photo and photo.filename:
        ext = os.path.splitext(photo.filename)[1].lower()
        if ext not in _ALLOWED_PHOTO_EXTS:
            raise ValueError("Photo must be JPG, PNG, or WEBP")
        os.makedirs(_COMPLAINT_UPLOAD_DIR, exist_ok=True)
        fname = f"cmp_{secrets.token_hex(8)}{ext}"
        photo.save(os.path.join(_COMPLAINT_UPLOAD_DIR, fname))
        photo_url = f"/static/uploads/complaints/{fname}"

    ref_code = f"CMP-{1000 + secrets.randbelow(9000)}"
    now = dt.datetime.now().isoformat(timespec="seconds")
    cur = db().execute(
        "INSERT INTO Complaints(user_id,ref_code,created_at,category,authority,description,address,lat,lon,photo_url,status) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (current_user_id(), ref_code, now, cat, authority, desc, address, lat, lon, photo_url, "Filed"),
    )
    db().commit()

    maps_link = f"https://www.google.com/maps?q={lat},{lon}" if (lat is not None and lon is not None) else (address or "Not specified")
    grievance_text = (
        f"Civic Waste & Sustainability Grievance [{ref_code}]\n"
        f"Target Authority: {authority}\n"
        f"Category: {cat}\n"
        f"Location: {address or 'GPS Coordinates'} ({maps_link})\n"
        f"Details: {desc}"
    )
    return jsonify({
        "ok": True,
        "id": cur.lastrowid,
        "ref_code": ref_code,
        "photo_url": photo_url,
        "grievance_text": grievance_text,
        "portals": {
            "bbmp": "https://sahaaya.bbmp.gov.in/",
            "cpgrams": "https://pgportal.gov.in/",
            "mygov": "https://www.mygov.in/",
        },
    }), 201

@app.patch("/api/complaints/<int:i>")
def set_complaint_status(i):
    s = body().get("status")
    if s not in ("Filed", "Submitted to Portal", "In Progress", "Resolved"):
        raise ValueError("Invalid complaint status")
    if session.get("is_supervisor"):
        cur = db().execute("UPDATE Complaints SET status=? WHERE id=?", (s, i))
    else:
        cur = db().execute("UPDATE Complaints SET status=? WHERE id=? AND user_id=?", (s, i, current_user_id()))
    db().commit()
    if cur.rowcount == 0:
        raise NotFoundError(f"Complaint {i} not found")
    return jsonify(ok=True)

@app.delete("/api/complaints/<int:i>")
def del_complaint(i):
    return _delete_row("Complaints", i)

# --- SUPERVISOR / ADMIN PANEL (Desktop-Only, Gmail + Encrypted Password) ---

def _is_mobile_ua():
    ua = request.headers.get("User-Agent", "").lower()
    return any(tok in ua for tok in ("android", "iphone", "ipad", "ipod", "mobile", "opera mini", "iemobile"))

@app.get("/api/supervisor/status")
def supervisor_status():
    if _is_mobile_ua():
        return jsonify({"authenticated": False, "mobile_blocked": True})
    return jsonify({"authenticated": bool(session.get("is_supervisor")), "email": session.get("supervisor_email")})

@app.post("/api/supervisor/login")
def supervisor_login():
    if _is_mobile_ua():
        return jsonify(error="Supervisor access is restricted to laptop/desktop browsers only."), 403
    d = body()
    email = _validate_gmail(d.get("email"))
    pw = str(d.get("password") or "")
    sup = db().execute("SELECT email, password_hash FROM SupervisorAuth WHERE id=1").fetchone()
    env_plain = os.environ.get("SUPERVISOR_PASSWORD", "").strip()
    email_ok = sup and email == sup["email"].lower()
    pw_ok = bool(pw) and (
        (env_plain and secrets.compare_digest(pw, env_plain))
        or (sup and check_password_hash(sup["password_hash"], pw))
    )
    if not (email_ok and pw_ok):
        return jsonify(error="Invalid supervisor Gmail or password"), 401
    session["is_supervisor"] = True
    session["supervisor_email"] = sup["email"]
    return jsonify({"authenticated": True, "email": sup["email"]})

@app.post("/api/supervisor/reset-password")
def supervisor_reset_password():
    if _is_mobile_ua():
        return jsonify(error="Supervisor access is restricted to laptop/desktop browsers only."), 403
    d = body()
    email = _validate_gmail(d.get("email"))
    cur_pw = str(d.get("current_password") or "")
    recovery_key = str(d.get("recovery_key") or "")
    new_pw = str(d.get("new_password") or "")
    if len(new_pw) < 6:
        raise ValueError("New password must be at least 6 characters")
    sup = db().execute("SELECT email, password_hash FROM SupervisorAuth WHERE id=1").fetchone()
    if not sup or email != sup["email"].lower():
        return jsonify(error="Supervisor Gmail does not match"), 401
    expected_recovery = os.environ.get("SUPERVISOR_RECOVERY_KEY", "verdantiq-reset")
    auth_ok = (cur_pw and check_password_hash(sup["password_hash"], cur_pw)) or (
        recovery_key and secrets.compare_digest(recovery_key, expected_recovery)
    )
    if not auth_ok:
        return jsonify(error="Enter your current password or valid recovery key"), 401
    db().execute("UPDATE SupervisorAuth SET password_hash=? WHERE id=1", (generate_password_hash(new_pw),))
    db().commit()
    return jsonify(ok=True, message="Supervisor password updated. Please sign in.")

@app.post("/api/supervisor/logout")
def supervisor_logout():
    session.pop("is_supervisor", None)
    session.pop("supervisor_email", None)
    return jsonify({"authenticated": False})

@app.get("/api/supervisor/data")
def supervisor_data():
    if _is_mobile_ua():
        return jsonify(error="Supervisor access is restricted to laptop/desktop browsers only."), 403
    if not session.get("is_supervisor"):
        return jsonify(error="Supervisor authentication required"), 401
    d = db()
    users = [dict(r) for r in d.execute("SELECT id, name, email, organization, created_at FROM Users ORDER BY id")]
    food = [dict(r) for r in d.execute(
        "SELECT f.*, COALESCE(u.name, 'Guest User') AS user_name, COALESCE(u.organization, 'Community') AS organization "
        "FROM FoodRecords f LEFT JOIN Users u ON f.user_id=u.id ORDER BY f.date DESC, f.id DESC"
    )]
    ewaste = [dict(r) for r in d.execute(
        "SELECT e.*, COALESCE(u.name, 'Guest User') AS user_name, COALESCE(u.organization, 'Community') AS organization "
        "FROM EWasteRecords e LEFT JOIN Users u ON e.user_id=u.id ORDER BY e.id DESC"
    )]
    waste_finder = [dict(r) for r in d.execute(
        "SELECT w.*, COALESCE(u.name, 'Guest User') AS user_name, COALESCE(u.organization, 'Community') AS organization "
        "FROM WasteFinderLogs w LEFT JOIN Users u ON w.user_id=u.id ORDER BY w.id DESC"
    )]
    complaints = [dict(r) for r in d.execute(
        "SELECT c.*, COALESCE(u.name, 'Guest User') AS user_name, COALESCE(u.organization, 'Community') AS organization "
        "FROM Complaints c LEFT JOIN Users u ON c.user_id=u.id ORDER BY c.id DESC"
    )]
    user_summaries = []
    for u in users:
        uid = u["id"]
        uf = [r for r in food if r["user_id"] == uid]
        ue = [r for r in ewaste if r["user_id"] == uid]
        uw = [r for r in waste_finder if r["user_id"] == uid]
        analysis = engine.analyse(engine.food_summary(uf), engine.ewaste_summary(ue), engine.waste_finder_summary(uw))
        user_summaries.append({
            **u,
            "counts": {"food": len(uf), "ewaste": len(ue), "waste_finder": len(uw)},
            "scores": analysis["scores"],
        })
    return jsonify({
        "users": user_summaries,
        "food": food,
        "ewaste": ewaste,
        "waste_finder": waste_finder,
        "complaints": complaints,
        "totals": {
            "users": len(users),
            "food": len(food),
            "ewaste": len(ewaste),
            "waste_finder": len(waste_finder),
            "complaints": len(complaints),
        },
    })

if __name__ == "__main__":
    app.run(debug=True)
