"""VERDANTIQ analysis engine: module summaries, scores, cross-domain note, ranked recommendations.
Everything here is transparent maths. Forecasts are PREDICTIONS, counts are MEASURED, savings are ESTIMATES."""
import numpy as np, pandas as pd

WEIGHTS = {"food": 0.35, "ewaste": 0.30, "energy": 0.35}  # provisional, document in your report

def clamp(x, lo=0.0, hi=100.0): return max(lo, min(hi, x))

def pathway(condition):
    return {"Working": "Reuse", "Repairable": "Repair"}.get(condition, "Recycle")

def trend_forecast(y, k=7):
    """Baseline: straight-line trend. Replace with a trained model only if it beats this on a test set."""
    y = np.asarray(y, float)
    if len(y) == 0: return []
    if len(y) == 1: return [round(float(y[0]), 1)] * k
    b, a = np.polyfit(np.arange(len(y)), y, 1)
    return [round(max(0.0, a + b * (len(y) + i)), 1) for i in range(k)]

def food_summary(rows):
    if not rows: return None
    rows = sorted(rows, key=lambda r: r["date"])
    prep = sum(r["prepared_kg"] for r in rows); waste = sum(r["wasted_kg"] for r in rows)
    ratio = waste / prep * 100 if prep else 0.0
    daily = [{"date": r["date"], "prepared_kg": round(r["prepared_kg"], 1),
              "consumed_kg": round(r["consumed_kg"], 1), "wasted_kg": round(r["wasted_kg"], 1)} for r in rows]
    return {"prepared_kg": round(prep, 1), "wasted_kg": round(waste, 1), "waste_ratio_pct": round(ratio, 1),
            "latest_waste_kg": rows[-1]["wasted_kg"], "forecast_7d_kg": trend_forecast([r["wasted_kg"] for r in rows]),
            "daily": daily,
            "score": round(clamp(100 - 4 * ratio), 1)}  # Food = 100 - 4 x waste%

def ewaste_summary(rows):
    if not rows: return None
    total = sum(r["quantity"] for r in rows)
    rec = sum(r["quantity"] for r in rows if r["status"] == "Recovered")
    by = {"Reuse": 0, "Repair": 0, "Recycle": 0}
    for r in rows:
        p = r["pathway"]
        by[p] = by.get(p, 0) + r["quantity"]
    return {"total": total, "recovered": rec, "pathways": by,
            "score": round(clamp(rec / total * 100), 1)}  # E-waste = recovered share of devices

def energy_summary(rows):
    if not rows: return None
    raw_df = pd.DataFrame(rows)
    df = raw_df.groupby("date", as_index=False)["kwh"].sum().sort_values("date")
    v = df["kwh"].to_numpy(float)
    flags = np.zeros(len(v), bool)
    if len(v) >= 7:  # z-score. IsolationForest is a possible upgrade once you have 60+ real days.
        flags = np.abs((v - v.mean()) / (v.std() or 1)) > 2
    unusual = [{"date": d, "kwh": round(float(k), 1)} for d, k, f in zip(df["date"], v, flags) if f]
    inc = 0.0
    if len(v) >= 14:
        a, b = v[-7:].sum(), v[-14:-7].sum()
        inc = (a - b) / b * 100 if b else 0.0
    by_bldg = raw_df.groupby("building", as_index=False)["kwh"].sum().sort_values("kwh", ascending=False)
    return {"avg_kwh_per_day": round(float(v.mean()), 1), "latest_kwh": round(float(v[-1]), 1),
            "weekly_change_pct": round(inc, 1), "unusual_days": unusual, "forecast_7d_kwh": trend_forecast(v),
            "daily": [{"date": d, "kwh": round(float(k), 1), "unusual": bool(f)} for d, k, f in zip(df["date"], v, flags)],
            "buildings": [{"building": str(b), "kwh": round(float(k), 1)} for b, k in zip(by_bldg["building"], by_bldg["kwh"])],
            "score": round(clamp(100 - 2 * max(0, inc) - 5 * len(unusual)), 1)}

def _rec(mod, title, why, evidence, etype, imp, urg, cost, feas):
    # priority = 0.4 impact + 0.25 urgency + 0.2 feasibility + 0.15 (6 - cost); each factor 1-5
    return {"module": mod, "title": title, "why": why, "evidence": evidence, "type": etype,
            "priority": round(imp * .4 + urg * .25 + feas * .2 + (6 - cost) * .15, 2)}

def analyse(F, E, N):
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
        pending = E["total"] - E["recovered"]; by = E["pathways"]
        recs.append(_rec("E-CYCLE", "Inspect pending devices for reuse or repair first",
            f"Reuse and repair keep devices in use longer than recycling. {pending} of {E['total']} items are not yet recovered.",
            f"Measured: {by['Reuse']} reuse, {by['Repair']} repair, {by['Recycle']} recycle (rule-based pathway).",
            "Measured", 1 + (100 - E["score"]) / 25, 3, 2, 4))
        if by["Recycle"]:
            recs.append(_rec("E-CYCLE", "Send recycle-pathway items to an authorised e-waste recycler",
                "Do not dismantle batteries or boards yourself.", f"Measured: {by['Recycle']} items for recycling.", "Measured", 3, 3, 2, 4))
    if N:
        u = N["unusual_days"]
        if u:
            recs.append(_rec("WATTWISE", "Investigate unusual consumption on " + ", ".join(x["date"] for x in u),
                "These readings are more than 2 standard deviations from average. They are signals to investigate, not proof of a fault.",
                "Measured: " + "; ".join(f"{x['kwh']} kWh" for x in u), "Measured", 3.5, 4, 1, 4))
        if N["weekly_change_pct"] > 5:
            recs.append(_rec("WATTWISE", "Audit high-load areas",
                f"The last 7 days use {N['weekly_change_pct']}% more than the 7 days before.",
                f"Measured comparison. Predicted next 7 days: {round(sum(N['forecast_7d_kwh']), 1)} kWh.", "Measured + Predicted",
                1 + N["weekly_change_pct"] / 10, 4, 3, 3))
    recs.sort(key=lambda r: -r["priority"])
    s = {"food": F and F["score"], "ewaste": E and E["score"], "energy": N and N["score"]}
    s["overall"] = round(sum(WEIGHTS[k] * s[k] for k in WEIGHTS), 1) if all(v is not None for v in s.values()) else None
    s["weights"] = WEIGHTS
    note = ("Observed side by side: these three results are not shown to cause each other."
            if F and E and N else "Add records in all three modules to see combined findings.")
    return {"scores": s, "food": F, "ewaste": E, "energy": N, "cross_domain_note": note, "recommendations": recs}
