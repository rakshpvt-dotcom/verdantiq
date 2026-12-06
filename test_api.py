import os, io, tempfile
os.environ["VERDANTIQ_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")
from app import app
c = app.test_client()

def test_flow():
    assert c.get("/").status_code == 200
    assert c.get("/manifest.webmanifest").status_code == 200
    assert c.get("/sw.js").status_code == 200
    assert c.get("/static/icons/icon-192.png").status_code == 200
    assert c.get("/api/health").get_json()["status"] == "ok"
    assert c.post("/api/food", json={"date": "2026-11-01", "prepared_kg": 100, "consumed_kg": 90, "wasted_kg": 20}).status_code == 400
    assert c.post("/api/food", json={"date": "2026-11-01", "prepared_kg": True, "consumed_kg": 0, "wasted_kg": 0}).status_code == 400
    assert c.post("/api/food", json={"date": "2026-11-01", "prepared_kg": float("nan"), "consumed_kg": 0, "wasted_kg": 0}).status_code == 400
    assert c.patch("/api/ewaste/9999", json={"status": "Recovered"}).status_code == 404
    assert c.patch("/api/waste-finder/logs/9999", json={"status": "Dropped Off"}).status_code == 404
    assert c.patch("/api/recommendations/9999", json={"status": "Done"}).status_code == 404
    assert c.post("/api/analyse").get_json()["scores"]["overall"] is None   # empty data must not crash

    cls = c.post("/api/waste-finder/classify", json={"query": "broken laptop battery"}).get_json()
    assert cls["category"] == "E-Waste & Batteries"
    assert c.post("/api/waste-finder/classify", json={"query": "Arduino Uno board"}).get_json()["category"] == "Microcontrollers & Maker Boards"
    assert c.post("/api/waste-finder/classify", json={"query": "Laptop RAM and motherboard"}).get_json()["category"] == "Laptop & PC Components"
    assert c.post("/api/waste-finder/classify", json={"query": "Wired mouse and keyboard"}).get_json()["category"] == "Peripherals & Cables"
    assert c.post("/api/waste-finder/classify", json={"query": "LCD monitor"}).get_json()["category"] == "Displays & Monitors"

    book_res = c.post("/api/waste-finder/logs", json={
        "item_query": "broken laptop battery",
        "facility_name": "City Eco Hub",
        "location_label": "Downtown",
        "distance_km": 2.5,
        "slot_date": "2026-12-10",
        "slot_time": "10:30 - 11:30",
        "estimated_kg": 1.5,
        "status": "Booked",
    })
    assert book_res.status_code == 201
    assert book_res.get_json()["booking_code"].startswith("VQ-")
    wf_rows = c.get("/api/waste-finder/logs").get_json()
    assert len(wf_rows) == 1 and wf_rows[0]["category"] == "E-Waste & Batteries"
    assert wf_rows[0]["slot_time"] == "10:30 - 11:30" and wf_rows[0]["estimated_kg"] == 1.5
    assert c.patch(f"/api/waste-finder/logs/{wf_rows[0]['id']}", json={"status": "Dropped Off"}).status_code == 200
    assert c.delete(f"/api/waste-finder/logs/{wf_rows[0]['id']}").status_code == 200

    search_res = c.post("/api/waste-finder/search", json={"query": "broken laptop battery", "lat": 12.9716, "lon": 77.5946})
    assert search_res.status_code == 200
    search_json = search_res.get_json()
    assert len(search_json["facilities"]) >= 1
    assert search_json["center"]["lat"] == 12.9716

    assert c.post("/api/ewaste", json={"date": "2026-11-02", "device_type": "Laptop", "quantity": 2, "condition": "Working"}).status_code == 201
    ew_rows = c.get("/api/ewaste").get_json()
    assert ew_rows[-1]["date"] == "2026-11-02"
    assert c.delete(f"/api/ewaste/{ew_rows[-1]['id']}").status_code == 200

    # User Gmail auth, password reset & supervisor desktop-only protection
    assert c.get("/api/supervisor/data").status_code == 401
    assert c.post("/api/supervisor/login", json={"email": "supervisor@gmail.com", "password": "wrong"}).status_code == 401
    assert c.post(
        "/api/supervisor/login",
        json={"email": "supervisor@gmail.com", "password": "verdantiq-admin"},
        headers={"User-Agent": "Mozilla/5.0 (Linux; Android 13; Mobile)"},
    ).status_code == 403

    assert c.post("/api/users/register", json={"name": "Alice", "email": "alice@yahoo.com", "password": "secret123"}).status_code == 400
    u1 = c.post("/api/users/register", json={"name": "Alice", "email": "alice@gmail.com", "organization": "Campus A", "password": "secret123"}).get_json()
    assert u1["name"] == "Alice" and u1["email"] == "alice@gmail.com"
    assert c.post("/api/users/reset-password", json={"email": "alice@gmail.com", "new_password": "newpass123"}).status_code == 200
    assert c.post("/api/users/login", json={"email": "alice@gmail.com", "password": "newpass123"}).status_code == 200

    assert c.post("/api/food", json={"date": "2026-12-01", "prepared_kg": 100, "consumed_kg": 80, "wasted_kg": 10}).status_code == 201
    assert c.post("/api/ewaste", json={"date": "2026-12-01", "device_type": "Monitor", "quantity": 2, "condition": "Working"}).status_code == 201
    assert c.post("/api/waste-finder/logs", json={
        "item_query": "plastic bottles",
        "facility_name": "Eco Hub",
        "location_label": "Campus A",
        "distance_km": 1.2,
        "slot_date": "2026-12-06",
        "slot_time": "09:00 - 10:00",
        "estimated_kg": 3.0,
        "status": "Booked",
    }).status_code == 201

    u2 = c.post("/api/users/register", json={"name": "Bob", "email": "bob@gmail.com", "organization": "Campus B", "password": "bobpass123"}).get_json()
    assert u2["name"] == "Bob"
    assert len(c.get("/api/food").get_json()) == 0

    cmp_res = c.post("/api/complaints", data={
        "category": "Garbage / Illegal Dumping",
        "authority": "BBMP & Govt. of India",
        "description": "Overflowing waste near Indiranagar 100ft Road",
        "address": "Indiranagar, Bengaluru",
        "lat": "12.9784",
        "lon": "77.6408",
        "photo": (io.BytesIO(b"\x89PNG\r\n\x1a\nfakeimg"), "dump.png"),
    }, content_type="multipart/form-data")
    assert cmp_res.status_code == 201
    cmp_json = cmp_res.get_json()
    assert cmp_json["ref_code"].startswith("CMP-") and cmp_json["photo_url"].endswith(".png")
    assert "bbmp" in cmp_json["portals"] and "cpgrams" in cmp_json["portals"]
    assert c.patch(f"/api/complaints/{cmp_json['id']}", json={"status": "Submitted to Portal"}).status_code == 200

    assert c.post("/api/supervisor/login", json={"email": "supervisor@gmail.com", "password": "verdantiq-admin"}).status_code == 200
    assert c.post("/api/supervisor/reset-password", json={
        "email": "supervisor@gmail.com",
        "current_password": "verdantiq-admin",
        "new_password": "supnewpass123",
    }).status_code == 200
    assert c.post("/api/supervisor/login", json={"email": "supervisor@gmail.com", "password": "supnewpass123"}).status_code == 200
    sup = c.get("/api/supervisor/data").get_json()
    assert sup["totals"]["food"] == 1 and sup["totals"]["waste_finder"] == 1
    assert any(u["name"] == "Alice" and u["email"] == "alice@gmail.com" and u["counts"]["food"] == 1 for u in sup["users"])
    assert c.post("/api/supervisor/logout").status_code == 200
    assert c.get("/api/supervisor/data").status_code == 401

    # Switch back to Alice and run analysis
    c.post("/api/users/login", json={"email": "alice@gmail.com", "password": "newpass123"})
    r = c.post("/api/analyse").get_json()
    assert 0 <= r["scores"]["overall"] <= 100 and r["recommendations"]
    assert c.get("/api/recommendations").get_json()[0]["priority"] >= c.get("/api/recommendations").get_json()[-1]["priority"]
    assert c.get("/api/summary").get_json()["scores"]["overall"] == r["scores"]["overall"]
    boot = c.get("/api/bootstrap").get_json()
    assert boot["summary"]["scores"]["overall"] == r["scores"]["overall"] and len(boot["food"]) > 0
    print("overall", r["scores"]["overall"], "| top action:", r["recommendations"][0]["title"])

if __name__ == "__main__":
    test_flow()
    print("ALL OK")
