import os, tempfile
os.environ["VERDANTIQ_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")
from app import app
c = app.test_client()

def test_flow():
    assert c.get("/").status_code == 200
    assert c.get("/api/health").get_json()["status"] == "ok"
    assert c.post("/api/food", json={"date": "2026-11-01", "prepared_kg": 100, "consumed_kg": 90, "wasted_kg": 20}).status_code == 400
    assert c.post("/api/food", json={"date": "2026-11-01", "prepared_kg": True, "consumed_kg": 0, "wasted_kg": 0}).status_code == 400
    assert c.post("/api/food", json={"date": "2026-11-01", "prepared_kg": float("nan"), "consumed_kg": 0, "wasted_kg": 0}).status_code == 400
    assert c.post("/api/energy", json={"date": "bad", "kwh": 5}).status_code == 400
    assert c.patch("/api/ewaste/9999", json={"status": "Recovered"}).status_code == 404
    assert c.patch("/api/recommendations/9999", json={"status": "Done"}).status_code == 404
    assert c.post("/api/analyse").get_json()["scores"]["overall"] is None   # empty data must not crash
    assert c.post("/api/ewaste", json={"date": "2026-11-02", "device_type": "Laptop", "quantity": 2, "condition": "Working"}).status_code == 201
    ew_rows = c.get("/api/ewaste").get_json()
    assert ew_rows[-1]["date"] == "2026-11-02"
    assert c.delete(f"/api/ewaste/{ew_rows[-1]['id']}").status_code == 200
    c.post("/api/sample")
    r = c.post("/api/analyse").get_json()
    assert r["sample_info"]["has_sample"] is True
    assert 0 <= r["scores"]["overall"] <= 100 and r["recommendations"]
    assert r["energy"]["unusual_days"][0]["date"] == "2026-11-17"            # the planted spike
    assert c.get("/api/recommendations").get_json()[0]["priority"] >= c.get("/api/recommendations").get_json()[-1]["priority"]
    assert c.get("/api/summary").get_json()["scores"]["overall"] == r["scores"]["overall"]
    boot = c.get("/api/bootstrap").get_json()
    assert boot["summary"]["scores"]["overall"] == r["scores"]["overall"] and len(boot["food"]) > 0
    print("overall", r["scores"]["overall"], "| top action:", r["recommendations"][0]["title"])
if __name__ == "__main__": test_flow(); print("ALL OK")
