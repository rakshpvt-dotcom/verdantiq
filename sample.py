"""SIMULATED demo data. Always labelled is_sample=1. Never present as live measurements."""
import datetime as dt
def generate():
    start = dt.date(2026, 11, 1); food, energy = [], []
    for i in range(21):
        d = (start + dt.timedelta(days=i)).isoformat()
        prep = 210 + (i % 7) * 8; waste = round(24 + i * .5 + (10 if i % 7 == 5 else 0), 1)
        food.append((d, prep, round(prep - waste, 1), waste))
        base = 235 + (10 if i % 7 < 5 else -15) + i * .6
        energy.append((d, "Main block", round(base + (85 if i == 16 else 0), 1)))
    ew = [("2026-11-03", "Laptop", 6, "Working", "Reuse", "Recovered"), ("2026-11-05", "Monitor", 5, "Repairable", "Repair", "Pending"),
          ("2026-11-09", "Printer", 4, "Broken", "Recycle", "Pending"), ("2026-11-12", "Keyboard", 3, "Broken", "Recycle", "Pending")]
    return food, ew, energy
