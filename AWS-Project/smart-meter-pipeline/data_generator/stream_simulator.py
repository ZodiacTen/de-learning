"""
stream_simulator.py
Simulates live smart meter events (the INCREMENTAL load).

Modes:
  normal      one reading per active meter for --date, plus a few duplicates and bad events
  correction  corrected readings for past dates, a few tariff changes, plus bad events

With --dry-run the events are saved to a file and nothing is sent to AWS.
Without it, the same events are sent to Kinesis.
"""
import argparse
import boto3
import csv
import json
import random
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from usage import BASE_KWH, day_factor

BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data"
TARIFFS = ["Standard", "Fixed", "Economy 7", "Time of Use"]

N_DUPLICATES = 5
N_MALFORMED = 3        # missing required field: caught by the Lambda function
N_INVALID_VALUE = 2    # negative kWh: caught by the Glue job
N_CORRECTIONS = 25
N_TARIFF_CHANGES = 3
STREAM_NAME = "smp-visakh-meter-events"
REGION = "eu-west-2"
BATCH_SIZE = 50


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_customers():
    with open(DATA / "full_load" / "customers.csv") as f:
        return [r for r in csv.DictReader(f)]


def load_valid_history(customers):
    """Valid history rows (good date, good kWh, known meter): corrections must point at real readings."""
    meters = {c["meter_id"] for c in customers}
    rows = []
    with open(DATA / "full_load" / "meter_readings_history.csv") as f:
        for r in csv.DictReader(f):
            d, k = r["reading_date"], r["kwh_consumed"]
            if r["meter_id"] in meters and len(d) == 10 and d[4] == "-" and k:
                try:
                    if 0 < float(k) < 100:
                        rows.append(r)
                except ValueError:
                    pass
    return rows


def bad_events(rng, customers, reading_date, make_id):
    events = []
    for i in range(N_MALFORMED):
        c = rng.choice(customers)
        e = {"event_id": make_id(), "event_type": "READING", "meter_id": c["meter_id"],
             "reading_date": reading_date, "kwh_consumed": round(rng.uniform(3, 12), 2)}
        del e[rng.choice(["meter_id", "kwh_consumed"])]
        events.append(e)
    for i in range(N_INVALID_VALUE):
        c = rng.choice(customers)
        events.append({"event_id": make_id(), "event_type": "READING", "meter_id": c["meter_id"],
                       "reading_date": reading_date, "kwh_consumed": -round(rng.uniform(1, 9), 2)})
    return events


def build_normal(rng, customers, reading_date, make_id):
    events = []
    for c in customers:
        if c["status"] != "ACTIVE":
            continue
        base = BASE_KWH[c["property_type"]] * day_factor(date.fromisoformat(reading_date))
        kwh = max(0.5, rng.gauss(base, base * 0.18))
        events.append({"event_id": make_id(), "event_type": "READING", "meter_id": c["meter_id"],
                       "reading_date": reading_date, "kwh_consumed": round(kwh, 2)})
    duplicates = [dict(e) for e in rng.sample(events, N_DUPLICATES)]   # same event_id sent twice
    events += duplicates
    events += bad_events(rng, customers, reading_date, make_id)
    return events, {"readings": len(events) - N_DUPLICATES - N_MALFORMED - N_INVALID_VALUE,
                    "duplicates": N_DUPLICATES, "malformed": N_MALFORMED, "invalid_value": N_INVALID_VALUE}


def build_correction(rng, customers, reading_date, make_id):
    history = load_valid_history(customers)
    since = (date.fromisoformat(reading_date) - timedelta(days=14)).isoformat()
    recent = [r for r in history if r["reading_date"] >= since]
    picked = rng.sample(recent, N_CORRECTIONS)
    events, changes = [], []
    for r in picked:
        new_kwh = round(float(r["kwh_consumed"]) * rng.uniform(1.2, 1.6), 2)
        events.append({"event_id": make_id(), "event_type": "CORRECTION", "meter_id": r["meter_id"],
                       "reading_date": r["reading_date"], "kwh_consumed": new_kwh})
        changes.append({"meter_id": r["meter_id"], "reading_date": r["reading_date"],
                        "old_kwh": float(r["kwh_consumed"]), "new_kwh": new_kwh})
    tariff_changes = []
    for c in rng.sample([c for c in customers if c["status"] == "ACTIVE"], N_TARIFF_CHANGES):
        new_tariff = rng.choice([t for t in TARIFFS if t != c["tariff_type"]])
        events.append({"event_id": make_id(), "event_type": "TARIFF_CHANGE", "meter_id": c["meter_id"],
                       "reading_date": reading_date, "new_tariff": new_tariff})
        tariff_changes.append({"meter_id": c["meter_id"], "old_tariff": c["tariff_type"], "new_tariff": new_tariff})
    events += bad_events(rng, customers, reading_date, make_id)
    summary = {"corrections": N_CORRECTIONS, "tariff_changes": N_TARIFF_CHANGES,
               "malformed": N_MALFORMED, "invalid_value": N_INVALID_VALUE,
               "correction_details": changes, "tariff_change_details": tariff_changes}
    return events, summary


def send_to_kinesis(events, run_name, delay):
    """Send events to Kinesis in batches with boto3."""
    kinesis = boto3.client("kinesis", region_name=REGION)
    sent = 0
    for start in range(0, len(events), BATCH_SIZE):
        batch = events[start:start + BATCH_SIZE]
        records = [
            {"Data": json.dumps({**e, "run_name": run_name}).encode("utf-8"),
             "PartitionKey": e["event_id"]}
            for e in batch
        ]
        response = kinesis.put_records(StreamName=STREAM_NAME, Records=records)
        if response["FailedRecordCount"]:
            raise SystemExit(f"{response['FailedRecordCount']} records failed in this batch")
        sent += len(batch)
        print(f"Sent {sent}/{len(events)}")
        time.sleep(delay * len(batch))
    print(f"DONE: {sent} events sent to {STREAM_NAME} as run {run_name}")


def main():
    p = argparse.ArgumentParser(description="Smart meter stream simulator")
    p.add_argument("--mode", choices=["normal", "correction"], required=True)
    p.add_argument("--date", required=True, help="reading date, YYYY-MM-DD")
    p.add_argument("--dry-run", action="store_true", help="save events to a file, send nothing")
    p.add_argument("--delay", type=float, default=0.05, help="seconds between events when sending")
    args = p.parse_args()

    rng = random.Random(f"{args.mode}-{args.date}")          # same inputs give the same events
    counter = iter(range(1, 100000))
    make_id = lambda: f"E{args.date.replace('-', '')}-{args.mode[0].upper()}{next(counter):04d}"
    customers = load_customers()

    build = build_normal if args.mode == "normal" else build_correction
    events, summary = build(rng, customers, args.date, make_id)
    rng.shuffle(events)                                       # mix good, duplicate and bad events
    for e in events:
        e["event_time"] = now_iso()

    out_dir = DATA / "stream"
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{args.mode}_{args.date}"

    if args.dry_run:
        with open(out_dir / f"{stem}.jsonl", "w") as f:
            for e in events:
                f.write(json.dumps(e) + "\n")
        with open(out_dir / f"{stem}_manifest.json", "w") as f:
            json.dump({"mode": args.mode, "date": args.date, "total_events": len(events), **summary}, f, indent=2)
        print(f"DRY RUN: {len(events)} events saved to {out_dir / (stem + '.jsonl')}")
        print("First 3 events:")
        for e in events[:3]:
            print(" ", json.dumps(e))
        print("Summary:", {k: v for k, v in summary.items() if not k.endswith("_details")})
    else:
        send_to_kinesis(events, stem, args.delay)


if __name__ == "__main__":
    main()
