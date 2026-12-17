import os
import psycopg2
from dotenv import load_dotenv

load_dotenv()

# Database connection settings
DB_CONFIG = {
    'host': 'localhost',
    'database': 'northwind',
    'user': 'postgres',
    'password': os.environ['DB_PASSWORD'],
    'port': 5432
}


def main():
    conn = None
    cursor = None
    try:
        # Step 1: Connect to PostgreSQL
        conn = psycopg2.connect(**DB_CONFIG)
        cursor = conn.cursor()
        print("Connected to PostgreSQL successfully!")

        # Step 2: Create the students table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS students (
                id SERIAL PRIMARY KEY,
                name VARCHAR(100) NOT NULL,
                email VARCHAR(100) UNIQUE,
                grade VARCHAR(2)
            )
        ''')
        conn.commit()
        print("Table 'students' created (or already exists).")

        # Step 3: Insert sample students (parameterized with %s)
        students_data = [
            ('Alice Johnson', 'alice@example.com', 'A'),
            ('Bob Smith', 'bob@example.com', 'B'),
            ('Charlie Brown', 'charlie@example.com', 'A')
        ]

        for student in students_data:
            try:
                cursor.execute(
                    'INSERT INTO students (name, email, grade) VALUES (%s, %s, %s)',
                    student
                )
            except psycopg2.errors.UniqueViolation:
                conn.rollback()
                print(f"Student {student[0]} already exists, skipping.")
                continue

        conn.commit()
        print("Sample students inserted.")

        # Step 4: Query all students
        print("\n--- All Students ---")
        cursor.execute('SELECT id, name, email, grade FROM students')
        rows = cursor.fetchall()
        for row in rows:
            print(f"ID: {row[0]}, Name: {row[1]}, Email: {row[2]}, Grade: {row[3]}")

        # Step 5: Query with filter (parameterized)
        grade_filter = 'A'
        print(f"\n--- Students with Grade '{grade_filter}' ---")
        cursor.execute(
            'SELECT id, name, email, grade FROM students WHERE grade = %s',
            (grade_filter,)
        )
        filtered = cursor.fetchall()
        for row in filtered:
            print(f"ID: {row[0]}, Name: {row[1]}, Email: {row[2]}, Grade: {row[3]}")

    except psycopg2.OperationalError as e:
        print(f"Connection error: {e}")
    except psycopg2.Error as e:
        print(f"Database error: {e}")
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()
            print("\nConnection closed.")

if __name__ == "__main__":
    main()