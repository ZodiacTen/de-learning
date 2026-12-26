"""
Firehose transformation Lambda for the smart meter stream.

For every record Firehose sends, this function:
  1. checks the record is valid JSON with all required fields,
  2. removes the run_name field and hands it to Firehose as a partition key,
     so the record lands in stream/<run_name>/ in the Bronze bucket,
  3. adds a newline so the S3 file is JSON Lines (one event per line).

Broken events never reach the clean stream. Each one goes, with the reason, to the
SQS dead letter queue, where the data team can look at it. It is also marked
ProcessingFailed, so Firehose keeps a copy under the errors/ prefix.
"""
import base64
import json
import os
import re

import boto3

sqs = boto3.client("sqs")

COMMON_FIELDS = ["event_id", "event_type", "event_time"]
FIELDS_BY_TYPE = {
    "READING": ["meter_id", "reading_date", "kwh_consumed"],
    "CORRECTION": ["meter_id", "reading_date", "kwh_consumed"],
    "TARIFF_CHANGE": ["meter_id", "new_tariff"],
}
RUN_NAME_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def find_problem(payload):
    """Return a short reason if the event is bad, otherwise None."""
    if not isinstance(payload, dict):
        return "NOT_A_JSON_OBJECT"
    for field in COMMON_FIELDS:
        if payload.get(field) in (None, ""):
            return f"MISSING_FIELD:{field}"
    event_type = payload["event_type"]
    if event_type not in FIELDS_BY_TYPE:
        return f"UNKNOWN_EVENT_TYPE:{event_type}"
    for field in FIELDS_BY_TYPE[event_type]:
        if payload.get(field) in (None, ""):
            return f"MISSING_FIELD:{field}"
    run_name = payload.get("run_name")
    if not isinstance(run_name, str) or not RUN_NAME_PATTERN.match(run_name):
        return "INVALID_RUN_NAME"
    return None


def send_to_dlq(broken):
    """Send broken events to the dead letter queue, 10 per call (the SQS limit)."""
    for start in range(0, len(broken), 10):
        entries = [{"Id": str(i), "MessageBody": json.dumps(b)}
                   for i, b in enumerate(broken[start:start + 10])]
        response = sqs.send_message_batch(QueueUrl=os.environ["DLQ_URL"], Entries=entries)
        if response.get("Failed"):
            # Firehose calls the function again when it fails, so no broken event is lost
            raise RuntimeError(f"Dead letter queue refused {len(response['Failed'])} events")


def lambda_handler(event, context):
    output, broken = [], []

    def reject(record, reason, content):
        print(json.dumps({"record_id": record["recordId"], "result": "ProcessingFailed", "reason": reason}))
        broken.append({"reason": reason, "event": content})
        output.append({"recordId": record["recordId"], "result": "ProcessingFailed", "data": record["data"]})

    for record in event["records"]:
        raw = base64.b64decode(record["data"])
        try:
            payload = json.loads(raw)
        except ValueError:
            reject(record, "INVALID_JSON", raw.decode("utf-8", "replace"))
            continue

        problem = find_problem(payload)
        if problem:
            reject(record, problem, payload)
            continue

        run_name = payload.pop("run_name")
        line = json.dumps(payload, separators=(",", ":")) + "\n"
        output.append({
            "recordId": record["recordId"],
            "result": "Ok",
            "data": base64.b64encode(line.encode("utf-8")).decode("utf-8"),
            "metadata": {"partitionKeys": {"run_name": run_name}},
        })
    if broken:
        send_to_dlq(broken)
    return {"records": output}
