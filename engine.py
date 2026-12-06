"""VERDANTIQ analysis engine: module summaries, AI waste classification, geospatial helpers, ranked recommendations.
Everything here is transparent maths and deterministic classification."""
import math
import numpy as np

WEIGHTS = {"food": 0.35, "ewaste": 0.30, "waste_finder": 0.35}

def clamp(x, lo=0.0, hi=100.0):
    return max(lo, min(hi, x))

def pathway(condition):
    return {"Working": "Reuse", "Repairable": "Repair"}.get(condition, "Recycle")

def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.asin(math.sqrt(a)), 2)

_WASTE_RULES = [
    {
        "keywords": ("arduino", "adrino", "uno", "nano", "esp32", "esp8266", "raspberry pi", "stm32", "microcontroller", "breadboard", "sensor", "relay", "servo", "stepper", "pcb", "jumper", "module"),
        "category": "Microcontrollers & Maker Boards",
        "pathway": "Makerspace Reuse / Component Harvest",
        "hazard_level": "Low to Moderate (Lead Solder)",
        "osm_keys": ("recycling:ewaste", "recycling:electrical_appliances", "recycling:small_appliances"),
        "handling_tip": "Keep functional Arduino/ESP boards, sensors, and breadboards dry in anti-static bags for campus/makerspace reuse; send damaged PCBs to e-waste.",
    },
    {
        "keywords": ("ram", "ssd", "hdd", "hard drive", "motherboard", "cpu", "processor", "gpu", "graphics card", "power supply", "psu", "heatsink", "cooling fan", "trackpad", "laptop component", "laptop part"),
        "category": "Laptop & PC Components",
        "pathway": "Component Recovery / Authorised E-Waste",
        "hazard_level": "Moderate (Capacitors / Heavy Metals)",
        "osm_keys": ("recycling:ewaste", "recycling:computers", "recycling:electrical_appliances"),
        "handling_tip": "Wipe SSDs/HDDs before drop-off, keep RAM/CPUs in protective sleeves for repair reuse, and avoid bending motherboard pins.",
    },
    {
        "keywords": ("mouse", "keyboard", "webcam", "headset", "usb", "hdmi", "ethernet", "cable", "wire", "charger", "adapter", "dongle", "router", "modem", "speaker", "peripheral"),
        "category": "Peripherals & Cables",
        "pathway": "E-Waste & Copper Cable Drop-Off",
        "hazard_level": "Low",
        "osm_keys": ("recycling:ewaste", "recycling:small_appliances", "recycling:electrical_appliances"),
        "handling_tip": "Bundle intact USB/HDMI cables and working mice/keyboards for reuse; non-working cables go to certified copper & plastic e-waste bins.",
    },
    {
        "keywords": ("monitor", "display", "lcd", "oled", "projector", "tv", "screen"),
        "category": "Displays & Monitors",
        "pathway": "Certified Display Recycler",
        "hazard_level": "Moderate (Glass / Backlight)",
        "osm_keys": ("recycling:ewaste", "recycling:tv_monitor", "recycling:electrical_appliances"),
        "handling_tip": "Do not crack or dismantle LCD/LED panels; wrap the screen edge and hand it over intact to a certified display recycler.",
    },
    {
        "keywords": ("battery", "batteries", "laptop battery", "li-ion", "lithium", "power bank", "ups", "laptop", "phone", "mobile", "tablet", "printer", "ewaste", "e-waste", "electronic", "appliance"),
        "category": "E-Waste & Batteries",
        "pathway": "Authorised E-Waste Drop-Off",
        "hazard_level": "Moderate (Heavy Metals / Li-Ion)",
        "osm_keys": ("recycling:ewaste", "recycling:batteries", "recycling:electrical_appliances", "recycling:small_appliances"),
        "handling_tip": "Keep lithium batteries intact, tape terminals, and never place in municipal trash. Wipe personal data before drop-off.",
    },
    {
        "keywords": ("food", "organic", "compost", "vegetable", "fruit", "coffee", "tea", "leftover", "kitchen", "scraps", "yard", "garden", "leaf", "leaves", "biodegradable"),
        "category": "Organic & Compostable",
        "pathway": "Composting / Biogas Facility",
        "hazard_level": "Low",
        "osm_keys": ("recycling:green_waste", "recycling:organic", "recycling:compost"),
        "handling_tip": "Separate from plastics, foil, and liquids. Store in a breathable bin prior to composting or anaerobic digestion.",
    },
    {
        "keywords": ("bulb", "cfl", "fluorescent", "led", "paint", "chemical", "oil", "solvent", "pesticide", "medical", "syringe", "medicine", "thermometer", "acid", "toxic", "hazard"),
        "category": "Hazardous Waste",
        "pathway": "Hazardous Material Collection Center",
        "hazard_level": "High",
        "osm_keys": ("recycling:hazardous_waste", "recycling:fluorescent_tubes", "recycling:waste_oil", "recycling:drugs"),
        "handling_tip": "Keep in original sealed container, avoid breakage (mercury/fumes), and deliver only to a licensed hazardous waste depot.",
    },
    {
        "keywords": ("plastic", "bottle", "pet", "hdpe", "cardboard", "paper", "box", "carton", "glass", "jar", "can", "aluminum", "aluminium", "tin", "metal", "scrap", "steel", "packaging"),
        "category": "Recyclable Packaging & Metal",
        "pathway": "Material Recovery / Recycling Point",
        "hazard_level": "Low",
        "osm_keys": ("recycling:plastic", "recycling:paper", "recycling:cardboard", "recycling:glass", "recycling:cans", "recycling:scrap_metal"),
        "handling_tip": "Rinse food residue, flatten cardboard boxes, and keep dry paper separate from wet containers.",
    },
]

def classify_waste_item(query):
    """AI-assisted waste classifier mapping free-text items to disposal category, OSM tags, and safety guidance."""
    q = (query or "").strip().lower()
    best = None
    best_hits = 0
    for rule in _WASTE_RULES:
        hits = sum(1 for kw in rule["keywords"] if kw in q)
        if hits > best_hits:
            best_hits = hits
            best = rule
    if not best:
        return {
            "query": query.strip() if query else "General Recyclables",
            "category": "General Recycling & Drop-Off",
            "pathway": "Nearest Civic Recycling Center",
            "hazard_level": "Low",
            "osm_keys": ("recycling:plastic", "recycling:paper", "recycling:glass", "recycling:ewaste"),
            "handling_tip": "Sort clean recyclables by material type and confirm accepted streams at the facility before drop-off.",
            "confidence": "Baseline",
        }
    return {
        "query": query.strip(),
        "category": best["category"],
        "pathway": best["pathway"],
        "hazard_level": best["hazard_level"],
        "osm_keys": best["osm_keys"],
        "handling_tip": best["handling_tip"],
        "confidence": "High" if best_hits >= 2 else "Matched",
    }

def trend_forecast(y, k=7):
    """Baseline: straight-line trend."""
    y = np.asarray(y, float)
    if len(y) == 0:
        return []
    if len(y) == 1:
        return [round(float(y[0]), 1)] * k
    b, a = np.polyfit(np.arange(len(y)), y, 1)
    return [round(max(0.0, a + b * (len(y) + i)), 1) for i in range(k)]

def food_summary(rows):
    if not rows:
        return None
    rows = sorted(rows, key=lambda r: r["date"])
    prep = sum(r["prepared_kg"] for r in rows)
    waste = sum(r["wasted_kg"] for r in rows)
    ratio = waste / prep * 100 if prep else 0.0
    daily = [{"date": r["date"], "prepared_kg": round(r["prepared_kg"], 1),
              "consumed_kg": round(r["consumed_kg"], 1), "wasted_kg": round(r["wasted_kg"], 1)} for r in rows]
    return {"prepared_kg": round(prep, 1), "wasted_kg": round(waste, 1), "waste_ratio_pct": round(ratio, 1),
            "latest_waste_kg": rows[-1]["wasted_kg"], "forecast_7d_kg": trend_forecast([r["wasted_kg"] for r in rows]),
            "daily": daily,
            "score": round(clamp(100 - 4 * ratio), 1)}

def ewaste_summary(rows):
    if not rows:
        return None
    total = sum(r["quantity"] for r in rows)
    rec = sum(r["quantity"] for r in rows if r["status"] == "Recovered")
    by = {"Reuse": 0, "Repair": 0, "Recycle": 0}
    for r in rows:
        p = r["pathway"]
        by[p] = by.get(p, 0) + r["quantity"]
    return {"total": total, "recovered": rec, "pathways": by,
            "score": round(clamp(rec / total * 100), 1)}

def waste_finder_summary(rows):
    if not rows:
        return None
    active = [r for r in rows if r.get("status") != "Cancelled"]
    if not active:
        return None
    total = len(active)
    dropped = sum(1 for r in active if r.get("status") == "Dropped Off")
    planned = total - dropped
    by_cat = {}
    for r in active:
        c = r.get("category") or "General Recycling & Drop-Off"
        by_cat[c] = by_cat.get(c, 0) + 1
    avg_dist = round(sum(float(r.get("distance_km") or 0) for r in active) / total, 1) if total else 0.0
    return {
        "total": total,
        "dropped_off": dropped,
        "planned": planned,
        "avg_distance_km": avg_dist,
        "by_category": by_cat,
        "score": round(clamp(dropped / total * 100), 1),
    }

def _rec(mod, title, why, evidence, etype, imp, urg, cost, feas):
    return {"module": mod, "title": title, "why": why, "evidence": evidence, "type": etype,
            "priority": round(imp * .4 + urg * .25 + feas * .2 + (6 - cost) * .15, 2)}

def analyse(F, E, W):
    recs = []
    if F:
        recs.append(_rec("FOODPRINT", "Review meal planning for the highest-waste items",
            f"Waste is {F['waste_ratio_pct']}% of food prepared; the trend forecast is {round(sum(F['forecast_7d_kg']), 1)} kg over 7 days.",
            f"Measured: {F['wasted_kg']} kg wasted of {F['prepared_kg']} kg prepared. Predicted: linear trend.",
            "Measured + Predicted", 1 + (100 - F["score"]) / 20, 3, 2, 4))
        recs.append(_rec("FOODPRINT", "Check surplus for safe redistribution",
            "Offer only fresh, unserved, safely stored food, and only to verified recipient organisations.",
            "Estimate: surplus is a candidate pool, not confirmed donatable.", "Estimated", 2.5, 3, 2, 3))
    if E:
        pending = E["total"] - E["recovered"]
        by = E["pathways"]
        recs.append(_rec("E-CYCLE", "Inspect pending devices for reuse or repair first",
            f"Reuse and repair keep devices in use longer than recycling. {pending} of {E['total']} items are not yet recovered.",
            f"Measured: {by['Reuse']} reuse, {by['Repair']} repair, {by['Recycle']} recycle (rule-based pathway).",
            "Measured", 1 + (100 - E["score"]) / 25, 3, 2, 4))
        if by["Recycle"]:
            recs.append(_rec("E-CYCLE", "Send recycle-pathway items to an authorised e-waste recycler",
                "Do not dismantle batteries or boards yourself.", f"Measured: {by['Recycle']} items for recycling.", "Measured", 3, 3, 2, 4))
    if W:
        if W["planned"] > 0:
            recs.append(_rec("WASTE FINDER", f"Complete {W['planned']} planned waste drop-off(s) at nearby facilities",
                f"{W['dropped_off']} of {W['total']} routed items have been dropped off (avg {W['avg_distance_km']} km away).",
                f"Measured: {W['planned']} planned drop-offs awaiting completion.", "Measured",
                1 + (100 - W["score"]) / 22, 4, 1, 4))
        haz = W["by_category"].get("Hazardous Waste", 0) + W["by_category"].get("E-Waste & Batteries", 0)
        if haz:
            recs.append(_rec("WASTE FINDER", "Prioritise certified drop-off for hazardous & battery streams",
                "Keep lithium cells and fluorescent tubes intact and route only to verified collection depots.",
                f"Classified: {haz} hazardous or e-waste item(s) logged.", "AI Classified", 3.5, 4, 2, 4))

    recs.sort(key=lambda r: -r["priority"])
    s = {"food": F and F["score"], "ewaste": E and E["score"], "waste_finder": W and W["score"]}
    s["overall"] = round(sum(WEIGHTS[k] * s[k] for k in WEIGHTS), 1) if all(v is not None for v in s.values()) else None
    s["weights"] = WEIGHTS
    note = ("Observed side by side across Foodprint, E-Cycle, and Waste Finder diversion."
            if F and E and W else "Add records in all three modules to see combined findings.")
    return {"scores": s, "food": F, "ewaste": E, "waste_finder": W, "cross_domain_note": note, "recommendations": recs}
