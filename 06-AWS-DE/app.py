import psycopg2
import psycopg2.extras
from flask import Flask, jsonify, request
import os
 
app = Flask(__name__)
 
 
def get_db_connection():
    """Open a new database connection."""
    return psycopg2.connect(
        host=os.environ['DB_HOST'],
        port=os.environ['DB_PORT'],
        dbname=os.environ['DB_NAME'],
        user=os.environ['DB_USER'],
        password=os.environ['DB_PASSWORD'],
    )
 
 
# ---- Setup ----
@app.route('/setup')
def setup():
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS students (
                id SERIAL PRIMARY KEY,
                name VARCHAR(100) NOT NULL,
                email VARCHAR(100) UNIQUE NOT NULL,
                course VARCHAR(100) NOT NULL,
                grade VARCHAR(2) CHECK (grade IN ('A','B','C','D','F')),
                age INTEGER CHECK (age > 0 AND age < 150)
            )
        ''')
        conn.commit()
        cursor.close()
        return jsonify({'message': 'Students table created successfully'})
    except psycopg2.Error as e:
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()
 
# ---- GET all students (with optional grade filter) ----
@app.route('/students', methods=['GET'])
def get_students():
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
 
        grade = request.args.get('grade')
        if grade:
            cursor.execute(
                'SELECT * FROM students WHERE grade = %s ORDER BY name',
                (grade.upper(),)
            )
        else:
            cursor.execute('SELECT * FROM students ORDER BY name')
 
        students = cursor.fetchall()
        cursor.close()
        return jsonify({'total': len(students), 'students': students})
    except psycopg2.Error as e:
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()
 
# ---- GET one student by ID ----
@app.route('/students/<int:student_id>', methods=['GET'])
def get_student(student_id):
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cursor.execute('SELECT * FROM students WHERE id = %s', (student_id,))
        student = cursor.fetchone()
        cursor.close()
 
        if not student:
            return jsonify({'error': f'Student with id {student_id} not found'}), 404
        return jsonify(student)
    except psycopg2.Error as e:
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()
 
# ---- POST create a student ----
@app.route('/students', methods=['POST'])
def create_student():
    conn = None
    try:
        data = request.get_json()
        if not data or 'name' not in data or 'email' not in data:
            return jsonify({'error': 'name and email are required'}), 400
 
        conn = get_db_connection()
        cursor = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cursor.execute(
            '''INSERT INTO students (name, email, course, grade, age)
               VALUES (%s, %s, %s, %s, %s)
               RETURNING id, name, email, course, grade, age''',
            (data['name'], data['email'], data.get('course'), data.get('grade'), data.get('age'))
        )
        new_student = cursor.fetchone()
        conn.commit()
        cursor.close()
        return jsonify(new_student), 201
    except psycopg2.errors.UniqueViolation:
        return jsonify({'error': 'A student with this email already exists'}), 409
    except psycopg2.errors.CheckViolation as e:
        return jsonify({'error': f'Validation failed: {e}'}), 400
    except psycopg2.Error as e:
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()
 
# ---- PUT update a student ----
@app.route('/students/<int:student_id>', methods=['PUT'])
def update_student(student_id):
    conn = None
    try:
        data = request.get_json()
        if not data:
            return jsonify({'error': 'Request body is required'}), 400
 
        conn = get_db_connection()
        cursor = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
 
        # Check if student exists
        cursor.execute('SELECT * FROM students WHERE id = %s', (student_id,))
        if not cursor.fetchone():
            cursor.close()
            return jsonify({'error': f'Student with id {student_id} not found'}), 404
 
        cursor.execute(
            '''UPDATE students
               SET name = COALESCE(%s, name),
                   email = COALESCE(%s, email),
                   course = COALESCE(%s, course),
                   grade = COALESCE(%s, grade),
                   age = COALESCE(%s, age)
               WHERE id = %s
               RETURNING id, name, email, grade, age''',
            (data.get('name'), data.get('email'), data.get('grade'), data.get('age'), student_id)
        )
        updated = cursor.fetchone()
        conn.commit()
        cursor.close()
        return jsonify(updated)
    except psycopg2.errors.UniqueViolation:
        return jsonify({'error': 'Email already in use'}), 409
    except psycopg2.errors.CheckViolation as e:
        return jsonify({'error': f'Validation failed: {e}'}), 400
    except psycopg2.Error as e:
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()
 
# ---- DELETE a student ----
@app.route('/students/<int:student_id>', methods=['DELETE'])
def delete_student(student_id):
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cursor.execute(
            'DELETE FROM students WHERE id = %s RETURNING id, name',
            (student_id,)
        )
        deleted = cursor.fetchone()
        conn.commit()
        cursor.close()
 
        if not deleted:
            return jsonify({'error': f'Student with id {student_id} not found'}), 404
        return jsonify({'message': f"Student '{deleted['name']}' deleted", 'id': deleted['id']})
    except psycopg2.Error as e:
        return jsonify({'error': str(e)}), 500
    finally:
        if conn:
            conn.close()
 
# ---- Error Handlers ----
@app.errorhandler(404)
def not_found(e):
    return jsonify({'error': 'Endpoint not found'}), 404
 
@app.errorhandler(405)
def method_not_allowed(e):
    return jsonify({'error': 'Method not allowed'}), 405
 
 
 
if __name__ == '__main__':
    app.run(debug=True)