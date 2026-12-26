"""Runs and checks the pipeline from the Mac Terminal. Uses the project .venv and the AWS SSO login.

  .venv/bin/python demo/pipeline.py full      start the full load workflow (by hand, always first)
  .venv/bin/python demo/pipeline.py replay    after a full load: add the stored stream files one by one
  .venv/bin/python demo/pipeline.py reset     clear the test data, then full + replay (about 30 minutes, before the demo)
  .venv/bin/python demo/pipeline.py watch     wait for the next run, show its steps, then the numbers (live demo)
  .venv/bin/python demo/pipeline.py check     show the numbers in Gold
  .venv/bin/python demo/pipeline.py history   show the tariff history (SCD type 2)
  .venv/bin/python demo/pipeline.py dlq       show the broken events in the dead letter queue
"""
import json
import os
import sys
import time

import boto3

os.environ.setdefault("AWS_PROFILE", "aws-data-engineering-visakh")
session = boto3.Session(region_name="eu-west-2")
ACCOUNT = session.client("sts").get_caller_identity()["Account"]
MACHINE = f"arn:aws:states:eu-west-2:{ACCOUNT}:stateMachine:smp-visakh-orchestrator"
BRONZE = "smp-visakh-bronze-ce7368"
REPLAY_ORDER = ["normal_2026-12-20", "normal_2026-12-21", "correction_2026-12-22", "normal_2026-12-23"]
sfn, s3, athena = session.client("stepfunctions"), session.client("s3"), session.client("athena")


def show(query):
    qid = athena.start_query_execution(QueryString=query, WorkGroup="smp-visakh-wg")["QueryExecutionId"]
    while True:
        status = athena.get_query_execution(QueryExecutionId=qid)["QueryExecution"]["Status"]
        if status["State"] in ("SUCCEEDED", "FAILED", "CANCELLED"):
            break
        time.sleep(1)
    if status["State"] != "SUCCEEDED":
        raise SystemExit(status["StateChangeReason"])
    rows = [[c.get("VarCharValue", "") for c in r["Data"]]
            for r in athena.get_query_results(QueryExecutionId=qid)["ResultSet"]["Rows"]]
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    for r in rows:
        print("  " + "  ".join(v.ljust(w) for v, w in zip(r, widths)))
    print()


def running():
    return [e["executionArn"] for e in
            sfn.list_executions(stateMachineArn=MACHINE, statusFilter="RUNNING")["executions"]]


def wait(arn):
    """Print each workflow step as it starts, until the run ends."""
    seen, start = set(), time.time()
    while True:
        events = [e for page in sfn.get_paginator("get_execution_history").paginate(executionArn=arn)
                  for e in page["events"]]
        for e in events:
            name = e.get("stateEnteredEventDetails", {}).get("name")
            if name and name not in seen:
                seen.add(name)
                if not name.startswith(("Start", "Wait", "Check", "Is", "View", "Dataset")):
                    print(f"  {e['timestamp']:%H:%M:%S}  {name}")
        run = sfn.describe_execution(executionArn=arn)
        if run["status"] != "RUNNING":
            print(f"  {run['status']} after {(run['stopDate'] - run['startDate']).seconds} seconds\n")
            return run["status"]
        if time.time() - start > 2400:
            raise SystemExit("Still running after 40 minutes, please check the Step Functions console")
        time.sleep(5)


def full():
    print("FULL LOAD")
    arn = sfn.start_execution(stateMachineArn=MACHINE, input=json.dumps({"mode": "full"}))["executionArn"]
    if wait(arn) != "SUCCEEDED":
        raise SystemExit("The full load failed. Read the failure email or the Step Functions console.")


def replay():
    for name in REPLAY_ORDER:
        print(f"INCREMENTAL LOAD {name}: file added to Bronze, EventBridge starts the workflow")
        for item in s3.list_objects_v2(Bucket=BRONZE, Prefix=f"replay/{name}/")["Contents"]:
            s3.copy_object(Bucket=BRONZE, CopySource={"Bucket": BRONZE, "Key": item["Key"]},
                           Key=item["Key"].replace("replay/", "stream/", 1))
        for _ in range(60):
            time.sleep(2)
            if running():
                break
        else:
            raise SystemExit("EventBridge did not start the workflow")
        if any(wait(arn) != "SUCCEEDED" for arn in running()):
            raise SystemExit("The incremental load failed")


def reset():
    if running():
        raise SystemExit("A run is active. Wait until it ends, then try again.")
    items = s3.list_objects_v2(Bucket=BRONZE, Prefix="stream/").get("Contents", [])
    for item in items:
        s3.delete_object(Bucket=BRONZE, Key=item["Key"])
    print(f"Removed {len(items)} file(s) from stream/. The originals stay in replay/.")
    sqs = session.client("sqs")
    sqs.purge_queue(QueueUrl=sqs.get_queue_url(QueueName="smp-visakh-meter-events-dlq")["QueueUrl"])
    print("Emptied the dead letter queue.\n")
    full()
    replay()
    check()


def watch():
    print("Waiting for a run to start (Ctrl+C to stop)...")
    done = set()
    while not running():
        time.sleep(2)
    while new := [a for a in running() if a not in done]:
        for arn in new:
            wait(arn)
            done.add(arn)
    check()


def check():
    print("GOLD NUMBERS")
    show("SELECT count(*) AS trusted_readings, round(sum(kwh_consumed), 2) AS total_kwh, "
         "sum(IF(is_corrected, 1, 0)) AS corrected FROM smp_visakh_gold_db.fact_meter_readings")
    show("SELECT run_id, source, rows_read AS read, rows_inserted AS inserted, rows_updated AS updated, "
         "tariff_changes AS tariffs, rows_rejected AS rejected, duplicates_removed AS duplicates, "
         "quality_result AS quality FROM smp_visakh_gold_db.pipeline_runs ORDER BY started_at")


def history():
    print("TARIFF HISTORY: customers with more than one version")
    show("SELECT customer_key, customer_id, version_number AS version, tariff_type, valid_from, valid_to, is_current "
         "FROM smp_visakh_gold_db.dim_customer WHERE customer_id IN (SELECT customer_id FROM "
         "smp_visakh_gold_db.dim_customer WHERE version_number > 1) ORDER BY customer_id, version_number")


def dlq():
    sqs = session.client("sqs")
    url = sqs.get_queue_url(QueueName="smp-visakh-meter-events-dlq")["QueueUrl"]
    found = {}
    for _ in range(5):  # looking does not remove the messages
        for m in sqs.receive_message(QueueUrl=url, MaxNumberOfMessages=10, WaitTimeSeconds=1,
                                     VisibilityTimeout=10).get("Messages", []):
            found[m["MessageId"]] = json.loads(m["Body"])
    print(f"DEAD LETTER QUEUE: {len(found)} broken event(s)")
    for body in found.values():
        print(f"  {body['reason']:30} {json.dumps(body['event'])}")


if __name__ == "__main__":
    commands = {f.__name__: f for f in (full, replay, reset, watch, check, history, dlq)}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        raise SystemExit(__doc__)
    commands[sys.argv[1]]()
