"""SIMULATED demo data. Always labelled is_sample=1. Never present as live measurements."""
import datetime as dt

def generate():
    start = dt.date(2026, 11, 1)
    food = []
    for i in range(21):
        d = (start + dt.timedelta(days=i)).isoformat()
        prep = 210 + (i % 7) * 8
        waste = round(24 + i * .5 + (10 if i % 7 == 5 else 0), 1)
        food.append((d, prep, round(prep - waste, 1), waste))

    ew = [
        ("2026-11-03", "Laptop", 6, "Working", "Reuse", "Recovered"),
        ("2026-11-05", "Monitor", 5, "Repairable", "Repair", "Pending"),
        ("2026-11-09", "Printer", 4, "Broken", "Recycle", "Pending"),
        ("2026-11-12", "Keyboard", 3, "Broken", "Recycle", "Pending"),
    ]

    wf = [
        ("2026-11-04", "Broken laptop battery", "E-Waste & Batteries", "Central Campus", "EcoCycle E-Waste Drop-Off", 2.4, "Dropped Off"),
        ("2026-11-08", "Plastic bottles & cardboard", "Recyclable Packaging & Metal", "North Gate", "Metro Civic Recycling Point", 1.2, "Dropped Off"),
        ("2026-11-14", "Fluorescent lab tubes", "Hazardous Waste", "Science Block", "GreenSafe Hazardous Depot", 4.8, "Planned"),
        ("2026-11-18", "Cafeteria vegetable scraps", "Organic & Compostable", "Dining Hall", "Community Compost Hub", 1.9, "Dropped Off"),
    ]
    return food, ew, wf
