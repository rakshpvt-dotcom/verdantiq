import os, json, math, sqlite3, datetime as dt
from flask import Flask, request, jsonify, g, render_template
import engine, sample

DB = os.environ.get("VERDANTIQ_DB", os.path.join(os.path.dirname(os.path.abspath(__file__)), "verdantiq.db"))
app = Flask(__name__)
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0
_INITIALIZED_DBS = set()
SCHEMA = """
CREATE TABLE IF NOT EXISTS Users(id INTEGER PRIMARY KEY, name TEXT, organization TEXT);
CREATE TABLE IF NOT EXISTS FoodRecords(id INTEGER PRIMARY KEY, date TEXT NOT NULL, prepared_kg REAL NOT NULL, consumed_kg REAL NOT NULL, wasted_kg REAL NOT NULL, is_sample INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS EWasteRecords(id INTEGER PRIMARY KEY, date TEXT NOT NULL, device_type TEXT NOT NULL, quantity INTEGER NOT NULL, condition TEXT NOT NULL, pathway TEXT NOT NULL, status TEXT DEFAULT 'Pending', image_ref TEXT, is_sample INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS EnergyRecords(id INTEGER PRIMARY KEY, date TEXT NOT NULL, building TEXT, kwh REAL NOT NULL, is_sample INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS AIResults(id INTEGER PRIMARY KEY, created_at TEXT, module TEXT, kind TEXT, payload TEXT);
CREATE TABLE IF NOT EXISTS Recommendations(id INTEGER PRIMARY KEY, created_at TEXT, module TEXT, title TEXT, explanation TEXT, evidence TEXT, evidence_type TEXT, priority REAL, status TEXT DEFAULT 'Open');
CREATE TABLE IF NOT EXISTS SustainabilityScores(id INTEGER PRIMARY KEY, created_at TEXT, overall REAL, food REAL, ewaste REAL, energy REAL);
CREATE TABLE IF NOT EXISTS Reports(id INTEGER PRIMARY KEY, created_at TEXT, filename TEXT);
"""

class NotFoundError(Exception):
    pass

def db():
    if "db" not in g:
        db_path = os.environ.get("VERDANTIQ_DB", DB)
        g.db = sqlite3.connect(db_path, timeout=10.0)
        g.db.row_factory = sqlite3.Row
        if db_path not in _INITIALIZED_DBS:
            g.db.executescript(SCHEMA)
            _INITIALIZED_DBS.add(db_path)
    return g.db

@app.teardown_appcontext
def close(_):
    d = g.pop("db", None)
    if d: d.close()

def rows(table, order="date"):  # table names come from this file only, never from users
    return [dict(r) for r in db().execute(f"SELECT * FROM {table} ORDER BY {order}")]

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
    cur = db().execute(f"DELETE FROM {table} WHERE id=?", (row_id,))
    db().commit()
    if cur.rowcount == 0: raise NotFoundError(f"Record {row_id} not found")
    return jsonify(ok=True)

@app.errorhandler(ValueError)
def bad(e): return jsonify(error=str(e)), 400

@app.errorhandler(NotFoundError)
def not_found(e): return jsonify(error=str(e)), 404

@app.get("/")
def index(): return render_template("index.html")

@app.get("/api/health")
def health(): return jsonify(app="VERDANTIQ", status="ok", docs="See README.md for endpoints")

@app.get("/api/food")
def list_food(): return jsonify(rows("FoodRecords"))

@app.post("/api/food")
def add_food():
    d = body(); date = date_(d); p, c, w = num(d, "prepared_kg"), num(d, "consumed_kg"), num(d, "wasted_kg")
    if c + w > p * 1.001: raise ValueError("consumed + wasted cannot exceed prepared")
    db().execute("INSERT INTO FoodRecords(date,prepared_kg,consumed_kg,wasted_kg) VALUES(?,?,?,?)", (date, p, c, w)); db().commit()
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
    db().execute("INSERT INTO EWasteRecords(date,device_type,quantity,condition,pathway,image_ref) VALUES(?,?,?,?,?,?)",
                 (date, d["device_type"].strip(), q, cond, engine.pathway(cond), d.get("image_ref"))); db().commit()
    return jsonify(ok=True, pathway=engine.pathway(cond)), 201

@app.patch("/api/ewaste/<int:i>")
def set_ew(i):
    s = body().get("status")
    if s not in ("Pending", "Recovered"): raise ValueError("status must be Pending or Recovered")
    cur = db().execute("UPDATE EWasteRecords SET status=? WHERE id=?", (s, i)); db().commit()
    if cur.rowcount == 0: raise NotFoundError(f"E-waste record {i} not found")
    return jsonify(ok=True)

@app.delete("/api/ewaste/<int:i>")
def del_ew(i): return _delete_row("EWasteRecords", i)

@app.get("/api/energy")
def list_en(): return jsonify(rows("EnergyRecords"))

@app.post("/api/energy")
def add_en():
    d = body(); date = date_(d); k = num(d, "kwh")
    db().execute("INSERT INTO EnergyRecords(date,building,kwh) VALUES(?,?,?)", (date, str(d.get("building") or "Main block").strip() or "Main block", k)); db().commit()
    return jsonify(ok=True), 201

@app.delete("/api/energy/<int:i>")
def del_en(i): return _delete_row("EnergyRecords", i)

def _build_analysis():
    food_rows = rows("FoodRecords"); ew_rows = rows("EWasteRecords", "id"); en_rows = rows("EnergyRecords")
    res = engine.analyse(engine.food_summary(food_rows), engine.ewaste_summary(ew_rows),
                         engine.energy_summary(en_rows))
    sample_counts = {
        "food": sum(1 for r in food_rows if r.get("is_sample")),
        "ewaste": sum(1 for r in ew_rows if r.get("is_sample")),
        "energy": sum(1 for r in en_rows if r.get("is_sample")),
    }
    res["sample_info"] = {
        "has_sample": any(sample_counts.values()),
        "counts": sample_counts,
        "totals": {"food": len(food_rows), "ewaste": len(ew_rows), "energy": len(en_rows)},
    }
    return res

@app.get("/api/summary")
def summary():
    return jsonify(_build_analysis())

@app.get("/api/bootstrap")
def bootstrap():
    return jsonify({
        "food": rows("FoodRecords"),
        "ewaste": rows("EWasteRecords", "id"),
        "energy": rows("EnergyRecords"),
        "recommendations": rows("Recommendations", "priority DESC"),
        "scores": rows("SustainabilityScores", "id"),
        "summary": _build_analysis(),
    })

@app.post("/api/analyse")
def analyse():
    res = _build_analysis()
    now = dt.datetime.now().isoformat(timespec="seconds"); c = db()
    c.execute("DELETE FROM Recommendations WHERE status='Open'")
    for r in res["recommendations"]:
        c.execute("INSERT INTO Recommendations(created_at,module,title,explanation,evidence,evidence_type,priority) VALUES(?,?,?,?,?,?,?)",
                  (now, r["module"], r["title"], r["why"], r["evidence"], r["type"], r["priority"]))
    c.execute("INSERT INTO AIResults(created_at,module,kind,payload) VALUES(?,?,?,?)", (now, "unified", "analysis", json.dumps(res)))
    s = res["scores"]
    if s["overall"] is not None:
        c.execute("INSERT INTO SustainabilityScores(created_at,overall,food,ewaste,energy) VALUES(?,?,?,?,?)", (now, s["overall"], s["food"], s["ewaste"], s["energy"]))
    c.commit(); return jsonify(res)

@app.get("/api/recommendations")
def recs(): return jsonify(rows("Recommendations", "priority DESC"))

@app.patch("/api/recommendations/<int:i>")
def set_rec(i):
    s = body().get("status")
    if s not in ("Open", "In progress", "Done"): raise ValueError("status must be Open, In progress or Done")
    cur = db().execute("UPDATE Recommendations SET status=? WHERE id=?", (s, i)); db().commit()
    if cur.rowcount == 0: raise NotFoundError(f"Recommendation {i} not found")
    return jsonify(ok=True)

@app.get("/api/scores")
def scores(): return jsonify(rows("SustainabilityScores", "id"))

@app.post("/api/sample")
def load_sample():
    food, ew, en = sample.generate(); c = db()
    c.executemany("INSERT INTO FoodRecords(date,prepared_kg,consumed_kg,wasted_kg,is_sample) VALUES(?,?,?,?,1)", food)
    c.executemany("INSERT INTO EWasteRecords(date,device_type,quantity,condition,pathway,status,is_sample) VALUES(?,?,?,?,?,?,1)", ew)
    c.executemany("INSERT INTO EnergyRecords(date,building,kwh,is_sample) VALUES(?,?,?,1)", en); c.commit()
    return jsonify(ok=True, note="Simulated sample data loaded. Label it as simulated in the demo.")

@app.post("/api/reset")
def reset():
    for t in ("FoodRecords", "EWasteRecords", "EnergyRecords", "AIResults", "Recommendations", "SustainabilityScores"): db().execute(f"DELETE FROM {t}")
    db().commit(); return jsonify(ok=True)

if __name__ == "__main__":
    app.run(debug=True)
