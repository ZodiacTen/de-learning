# Problem 2: Student Directory API - Full CRUD
# Author: Visakh
#
'''
Problem 2: Student Directory API — Full CRUD
Build a REST API to manage a student directory using an in-memory list. No database required — store all data in a Python list of dictionaries.
Setup — start with this data:
from flask import Flask, jsonify, request

app = Flask(__name__)

# In-memory data store
students = [
    {"id": 1, "name": "Aarav", "grade": "A", "email": "aarav@school.com"},
    {"id": 2, "name": "Priya", "grade": "B", "email": "priya@school.com"},
    {"id": 3, "name": "Rohan", "grade": "A", "email": "rohan@school.com"},
]
next_id = 4  # Auto-increment ID counter
Requirements:
1.  GET /students — Return all students as a JSON list (8 marks)
2.  GET /students/<id> — Return a single student by ID, or 404 with {"error": "Student not found"} (8 marks)
3.  POST /students — Create a new student from JSON body (name, grade, email required). Return the created student with 201 status. If any field is missing, return 400 with {"error": "Missing required field: <field>"} (8 marks)
4.  PUT /students/<id> — Update an existing student. Return the updated student, or 404 if not found (8 marks)
5.  DELETE /students/<id> — Delete a student. Return {"message": "Student deleted"} with 200, or 404 if not found (8 marks)
Test your code:
# curl http://127.0.0.1:5000/students
# curl http://127.0.0.1:5000/students/1
# curl http://127.0.0.1:5000/students/99   (should return 404)
#
# curl -X POST http://127.0.0.1:5000/students \
#   -H "Content-Type: application/json" \
#   -d '{"name": "Sneha", "grade": "A", "email": "sneha@school.com"}'
#
# curl -X PUT http://127.0.0.1:5000/students/1 \
#   -H "Content-Type: application/json" \
#   -d '{"grade": "A+"}'
#
# curl -X DELETE http://127.0.0.1:5000/students/2
# curl http://127.0.0.1:5000/students   (should show 3 students now)
'''
# Run:   python app.py

from flask import Flask, jsonify, request

app = Flask(__name__)

# In-memory data store
students = [
    {"id": 1, "name": "Aarav", "grade": "A", "email": "aarav@school.com"},
    {"id": 2, "name": "Priya", "grade": "B", "email": "priya@school.com"},
    {"id": 3, "name": "Rohan", "grade": "A", "email": "rohan@school.com"},
]
next_id = 4  # Auto-increment ID counter

REQUIRED_FIELDS = ["name", "grade", "email"]


def find_student(student_id):
    """Return the student with this id, or None if there is no match."""
    for student in students:
        if student["id"] == student_id:
            return student
    return None


def not_found():
    return jsonify({"error": "Student not found"}), 404


# 1. GET /students - all students
@app.route("/students", methods=["GET"])
def get_students():
    return jsonify(students), 200


# 2. GET /students/<id> - one student
@app.route("/students/<int:student_id>", methods=["GET"])
def get_student(student_id):
    student = find_student(student_id)
    if student is None:
        return not_found()
    return jsonify(student), 200


# 3. POST /students - create a student
@app.route("/students", methods=["POST"])
def create_student():
    global next_id                # needed so we change the global counter

    data = request.get_json(silent=True) or {}   # empty dict if body is missing or not JSON

    for field in REQUIRED_FIELDS:
        if field not in data:
            return jsonify({"error": f"Missing required field: {field}"}), 400

    student = {
        "id": next_id,
        "name": data["name"],
        "grade": data["grade"],
        "email": data["email"],
    }
    students.append(student)
    next_id += 1
    return jsonify(student), 201


# 4. PUT /students/<id> - update a student
@app.route("/students/<int:student_id>", methods=["PUT"])
def update_student(student_id):
    student = find_student(student_id)
    if student is None:
        return not_found()

    data = request.get_json(silent=True) or {}

    # Only change the fields that were sent. The id is never changed.
    for field in REQUIRED_FIELDS:
        if field in data:
            student[field] = data[field]

    return jsonify(student), 200


# 5. DELETE /students/<id> - delete a student
@app.route("/students/<int:student_id>", methods=["DELETE"])
def delete_student(student_id):
    student = find_student(student_id)
    if student is None:
        return not_found()

    students.remove(student)
    return jsonify({"message": "Student deleted"}), 200


if __name__ == "__main__":
    app.run(debug=True, port=5000)
