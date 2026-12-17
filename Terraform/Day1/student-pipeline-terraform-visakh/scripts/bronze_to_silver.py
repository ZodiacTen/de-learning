import boto3, json, sys
from datetime import datetime

from awsglue.utils import getResolvedOptions
args = getResolvedOptions(sys.argv, ["BUCKET_NAME"])
BUCKET = args["BUCKET_NAME"]
s3 = boto3.client("s3")

def get_bronze_data():
    response = s3.list_objects_v2(Bucket=BUCKET, Prefix="bronze/students/")
    all_students = []
    for obj in response.get("Contents", []):
        if obj["Key"].endswith(".json"):
            data = s3.get_object(Bucket=BUCKET, Key=obj["Key"])
            content = json.loads(data["Body"].read())
            if isinstance(content, dict) and "students" in content:
                all_students.extend(content["students"])
            elif isinstance(content, list):
                all_students.extend(content)
    return all_students

def clean_data(students):
    seen_ids = set()
    cleaned = []
    for s in students:
        if not s.get("name") or s.get("grade") is None: continue
        if s["id"] in seen_ids: continue
        seen_ids.add(s["id"])
        cleaned.append({
            "id": int(s["id"]),
            "name": str(s["name"]).strip(),
            "age": int(s["age"]),
            "course": str(s["course"]).strip(),
            "email": str(s.get("email", "")).strip(),
            "grade": str(s["grade"]).strip().upper(),
            "processed_at": datetime.utcnow().isoformat()
        })
    return cleaned

students = get_bronze_data()
print(f"Read {len(students)} records from bronze/")
cleaned = clean_data(students)
print(f"Cleaned to {len(cleaned)} unique records")
dt = datetime.utcnow().strftime("%Y-%m-%d")
key = f"silver/students/dt={dt}/students.json"
s3.put_object(Bucket=BUCKET, Key=key, Body=json.dumps(cleaned, indent=2), ContentType="application/json")
print(f"Wrote {len(cleaned)} records to silver: {key}")