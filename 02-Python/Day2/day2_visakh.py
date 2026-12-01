# ============================================================
# Python Day 2 Assignment
# ============================================================

# ------------------------------------------------------------
# Question 1: Student grade tracker
# Build a student grade tracker using a list of dicts. Each dict
# holds name, scores (list) and computed average. Sort the list
# by average descending and print the leaderboard.
# ------------------------------------------------------------

# Step 1: List of dictionaries, one dictionary per student
students = [
    {"name": "Asha",  "scores": [85, 90, 78]},
    {"name": "Ravi",  "scores": [92, 88, 95]},
    {"name": "Meera", "scores": [70, 65, 80]},
    {"name": "John",  "scores": [88, 76, 91]},
    {"name": "Priya", "scores": [95, 98, 92]},
]

# Step 2: Calculate the average and add it to each dictionary
for student in students:
    total = sum(student["scores"])
    count = len(student["scores"])
    student["average"] = total / count


# Step 3: A small function that tells sort() what to sort by
def get_average(student):
    return student["average"]


# Step 4: Sort the list by average, highest first
students.sort(key=get_average, reverse=True)

# Step 5: Print the leaderboard
print("Leaderboard")
print("-----------")
for rank, student in enumerate(students, start=1):
    print(f"{rank}. {student['name']:<8} {student['average']:.2f}")


# ------------------------------------------------------------
# Question 2: Comprehensions
# Write a list comprehension that filters even numbers from a
# range and squares them, then write an equivalent dict
# comprehension mapping each word in a sentence to its length.
# ------------------------------------------------------------

# Part A: List comprehension (even numbers from 1 to 10, squared)
even_squares = [n ** 2 for n in range(1, 11) if n % 2 == 0]
print("Even squares:", even_squares)

# The same logic with a normal for loop, for comparison
even_squares_loop = []
for n in range(1, 11):
    if n % 2 == 0:
        even_squares_loop.append(n ** 2)
print("Using a loop:", even_squares_loop)

# Part B: Dict comprehension (each word mapped to its length)
sentence = "Python makes data engineering simple"
word_lengths = {word: len(word) for word in sentence.split()}
print("Word lengths:", word_lengths)


# ------------------------------------------------------------
# Question 3: CSV file
# Read a CSV file with the csv module, parse every row into a
# dict, compute column averages, and write a summary CSV with
# the results.
# ------------------------------------------------------------
import csv
from pathlib import Path

# Files are saved in the same folder as this script
script_folder = Path(__file__).parent
input_file = script_folder / "scores.csv"
summary_file = script_folder / "scores_summary.csv"

# Step 1: Create a sample input CSV file
sample_rows = [
    ["name", "maths", "science", "english"],
    ["Asha", 85, 90, 78],
    ["Ravi", 92, 88, 95],
    ["Meera", 70, 65, 80],
    ["John", 88, 76, 91],
    ["Priya", 95, 98, 92],
]
with open(input_file, "w", newline="") as file:
    writer = csv.writer(file)
    writer.writerows(sample_rows)

# Step 2: Read the CSV file, every row becomes a dict
rows = []
with open(input_file, newline="") as file:
    reader = csv.DictReader(file)
    for row in reader:
        rows.append(row)

print("First row as a dict:", rows[0])

# Step 3: Compute the average of each score column
columns = ["maths", "science", "english"]
averages = {}
for column in columns:
    total = 0
    for row in rows:
        total += float(row[column])      # CSV values are text, so convert
    averages[column] = total / len(rows)

# Step 4: Write the summary CSV file
with open(summary_file, "w", newline="") as file:
    writer = csv.writer(file)
    writer.writerow(["subject", "average"])
    for column, average in averages.items():
        writer.writerow([column, round(average, 2)])

print("Summary file created:", summary_file.name)
for column, average in averages.items():
    print(f"{column:<10} {average:.2f}")


# ------------------------------------------------------------
# Question 4: os and pathlib
# Use the os and pathlib modules to walk a directory tree, list
# all .txt files, and print their sizes in a formatted table.
# ------------------------------------------------------------
import os

# Step 1: Create a small sample folder tree to walk through
base = script_folder / "sample_files"
(base / "notes").mkdir(parents=True, exist_ok=True)
(base / "logs").mkdir(parents=True, exist_ok=True)

(base / "readme.txt").write_text("Hello from the main folder.")
(base / "notes" / "day1.txt").write_text("Python notes for day one.\nVariables and loops.")
(base / "logs" / "run.txt").write_text("Run started.\nRun finished.\nNo errors.")
(base / "logs" / "data.csv").write_text("a,b\n1,2")    # not a .txt file

# Step 2: Walk the tree and collect the .txt files
txt_files = []
for folder_path, folder_names, file_names in os.walk(base):
    for file_name in file_names:
        file_path = Path(folder_path) / file_name
        if file_path.suffix == ".txt":
            size = file_path.stat().st_size
            txt_files.append((file_path.relative_to(base), size))

txt_files.sort()

# Step 3: Print the formatted table
print()
print(f"{'File':<22} {'Size (bytes)':>12}")
print("-" * 35)
total_size = 0
for file_name, size in txt_files:
    print(f"{str(file_name):<22} {size:>12}")
    total_size += size
print("-" * 35)
print(f"{'Total':<22} {total_size:>12}")
