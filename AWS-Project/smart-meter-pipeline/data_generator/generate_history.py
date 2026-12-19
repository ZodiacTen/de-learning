"""
generate_history.py
Creates the FULL LOAD files for the smart meter pipeline (synthetic data, fixed seed).

Output (in ../data/full_load/):
  customers.csv, tariffs.csv, meter_readings_history.csv, injection_manifest.json
"""
import csv
import json
import random
from datetime import date, timedelta
from pathlib import Path

SEED = 42
N_CUSTOMERS = 300
HISTORY_DAYS = 30
END_DATE = date(2026, 12, 19)                      # last day of history
START_DATE = END_DATE - timedelta(days=HISTORY_DAYS - 1)

REGIONS = ["London", "South East", "North West", "West Midlands", "Scotland", "Wales"]
REGION_WEIGHTS = [25, 20, 18, 15, 14, 8]
TARIFFS = ["Standard", "Fixed", "Economy 7", "Time of Use"]
TARIFF_WEIGHTS = [40, 30, 15, 15]
PROPERTIES = ["Flat", "Terraced", "Semi-detached", "Detached"]
PROPERTY_WEIGHTS = [30, 30, 25, 15]
BASE_KWH = {"Flat": 5.5, "Terraced": 7.5, "Semi-detached": 9.0, "Detached": 11.0}

# Illustrative rates only (not real supplier prices)
TARIFF_TABLE = [
    ("Standard", 27.0, 55.0),
    ("Fixed", 25.0, 52.0),
    ("Economy 7", 22.0, 58.0),
    ("Time of Use", 24.0, 54.0),
]

# Share of the clean readings affected by each injected error
PCT_DUPLICATE = 0.03
PCT_MISSING = 0.02
PCT_BAD_KWH = 0.01
PCT_BAD_DATE = 0.01
PCT_UNKNOWN_METER = 0.01

random.seed(SEED)
out_dir = Path(__file__).resolve().parent.parent / "data" / "full_load"
out_dir.mkdir(parents=True, exist_ok=True)


def make_customers():
    used_meters = set()
    customers = []
    for i in range(1, N_CUSTOMERS + 1):
        while True:
            meter_id = "12" + "".join(random.choices("0123456789", k=11))   # 13 digits, MPAN style
            if meter_id not in used_meters:
                used_meters.add(meter_id)
                break
        start = date(2018, 1, 1) + timedelta(days=random.randint(0, 2900))
        customers.append({
            "customer_id": f"C{i:04d}",
            "meter_id": meter_id,
            "region": random.choices(REGIONS, REGION_WEIGHTS)[0],
            "tariff_type": random.choices(TARIFFS, TARIFF_WEIGHTS)[0],
            "property_type": random.choices(PROPERTIES, PROPERTY_WEIGHTS)[0],
            "start_date": start.isoformat(),
            "status": "ACTIVE",
        })
    # About 5% of customers have left: no readings for the last 10 days
    for c in random.sample(customers, int(N_CUSTOMERS * 0.05)):
        c["status"] = "INACTIVE"
    return customers


def make_clean_readings(customers):
    rows = []
    n = 0
    for day_index in range(HISTORY_DAYS):
        d = START_DATE + timedelta(days=day_index)
        weekend = 1.08 if d.weekday() >= 5 else 1.0
        winter = 1.0 + 0.004 * day_index                     # gets slightly colder over time
        for c in customers:
            if c["status"] == "INACTIVE" and day_index >= HISTORY_DAYS - 10:
                continue
            base = BASE_KWH[c["property_type"]] * weekend * winter
            kwh = max(0.5, random.gauss(base, base * 0.18))
            n += 1
            rows.append({
                "reading_id": f"R{n:06d}",
                "meter_id": c["meter_id"],
                "reading_date": d.isoformat(),
                "kwh_consumed": f"{kwh:.2f}",
                "reading_type": random.choices(["Actual", "Estimated"], [88, 12])[0],
            })
    return rows


def inject_errors(rows, customers):
    total = len(rows)
    n_dup, n_miss = round(total * PCT_DUPLICATE), round(total * PCT_MISSING)
    n_kwh, n_date = round(total * PCT_BAD_KWH), round(total * PCT_BAD_DATE)
    n_unknown = round(total * PCT_UNKNOWN_METER)

    # Pick different rows for each error type so the counts stay exact
    picks = random.sample(range(total), n_dup + n_miss + n_kwh + n_date)
    dup_idx = set(picks[:n_dup])
    miss_idx = picks[n_dup:n_dup + n_miss]
    kwh_idx = picks[n_dup + n_miss:n_dup + n_miss + n_kwh]
    date_idx = picks[n_dup + n_miss + n_kwh:]

    for i in miss_idx:                                       # blank one required field
        rows[i][random.choice(["meter_id", "reading_date", "kwh_consumed"])] = ""
    for i in kwh_idx:                                        # negative or impossible kWh
        rows[i]["kwh_consumed"] = random.choice([f"-{random.uniform(1, 9):.2f}", f"{random.uniform(500, 900):.2f}"])
    bad_formats = ["%d/%m/%Y", "%Y/%m/%d", "%d-%b-%Y", "INVALID"]
    unparseable = 0
    for i in date_idx:                                       # wrong date formats
        fmt = random.choice(bad_formats)
        if fmt == "INVALID":
            rows[i]["reading_date"] = "2026-13-45"
            unparseable += 1
        else:
            rows[i]["reading_date"] = date.fromisoformat(rows[i]["reading_date"]).strftime(fmt)

    final = []
    for i, r in enumerate(rows):                             # exact duplicates, placed right after the original
        final.append(r)
        if i in dup_idx:
            final.append(dict(r))

    next_id = total + 1
    for _ in range(n_unknown):                               # readings for meters that are not customers
        r = dict(random.choice(rows))
        r["reading_id"] = f"R{next_id:06d}"
        r["meter_id"] = "99" + "".join(random.choices("0123456789", k=11))
        next_id += 1
        final.insert(random.randint(0, len(final)), r)

    manifest = {
        "clean_rows_before_errors": total,
        "duplicates_added": n_dup,
        "missing_required_field": n_miss,
        "invalid_kwh": n_kwh,
        "bad_date_format_total": n_date,
        "bad_date_unparseable": unparseable,
        "bad_date_parseable": n_date - unparseable,
        "unknown_meter_rows_added": n_unknown,
        "total_rows_in_file": len(final),
        "expected_rejected": n_miss + n_kwh + unparseable + n_unknown,
        "expected_in_silver_after_dedup": total - n_miss - n_kwh - unparseable,
    }
    return final, manifest


def write_csv(path, fieldnames, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    customers = make_customers()
    readings, manifest = inject_errors(make_clean_readings(customers), customers)

    write_csv(out_dir / "customers.csv",
              ["customer_id", "meter_id", "region", "tariff_type", "property_type", "start_date", "status"], customers)
    write_csv(out_dir / "meter_readings_history.csv",
              ["reading_id", "meter_id", "reading_date", "kwh_consumed", "reading_type"], readings)
    with open(out_dir / "tariffs.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["tariff_type", "unit_rate_p_per_kwh", "standing_charge_p_per_day"])
        w.writerows(TARIFF_TABLE)
    with open(out_dir / "injection_manifest.json", "w") as f:
        json.dump(manifest, f, indent=2)

    print(f"History period : {START_DATE} to {END_DATE}")
    print(f"customers.csv  : {len(customers)} rows")
    print(f"tariffs.csv    : {len(TARIFF_TABLE)} rows")
    print(f"readings file  : {len(readings)} rows")
    print(json.dumps(manifest, indent=2))
    print(f"Files written to: {out_dir}")
