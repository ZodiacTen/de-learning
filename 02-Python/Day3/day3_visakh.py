# Python Fundamentals Assignment (Day 3)
# Author: Visakh

import csv
import json
import math
import random
from datetime import date, timedelta
from pathlib import Path


def section(title):
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)


# ============================================================
# Q1. Variables and Data Types
# ============================================================
section("Q1. Variables and Data Types")

product_name = "Wireless Mouse"   # string
price = 24.99                     # float
quantity = 40                     # integer
is_available = True               # boolean

print("Product name:", product_name, "| type:", type(product_name))
print("Price:", price, "| type:", type(price))
print("Quantity in stock:", quantity, "| type:", type(quantity))
print("Is available:", is_available, "| type:", type(is_available))

total_value = price * quantity
print(f"Total inventory value: ${total_value:.2f}")


# ============================================================
# Q2. String Operations
# ============================================================
section("Q2. String Operations")

sentence = "python programming is fun and powerful"

# a) Title case
print("a) Title case:", sentence.title())

# b) Count the letter "p" (case-insensitive)
print('b) Count of "p":', sentence.lower().count("p"))

# c) Replace "fun" with "exciting"
print("c) Replaced:", sentence.replace("fun", "exciting"))

# d) Extract "programming" using slicing
# "python " is 7 characters, "programming" is 11 characters (index 7 to 18)
print("d) Sliced word:", sentence[7:18])

# e) Starts with "python" and ends with "powerful"
print('e) Starts with "python":', sentence.startswith("python"))
print('e) Ends with "powerful":', sentence.endswith("powerful"))


# ============================================================
# Q3. Conditionals
# ============================================================
section("Q3. Conditionals")


def print_grade(score):
    if score >= 90:
        grade = "Grade: A+ (Outstanding)"
    elif score >= 80:
        grade = "Grade: A (Excellent)"
    elif score >= 70:
        grade = "Grade: B (Good)"
    elif score >= 60:
        grade = "Grade: C (Average)"
    elif score >= 50:
        grade = "Grade: D (Below Average)"
    else:
        grade = "Grade: F (Fail)"

    result = "Pass" if score >= 50 else "Fail"
    print(f"Score {score}: {grade} | {result}")


for test_score in [95, 73, 45]:
    print_grade(test_score)


# ============================================================
# Q4. Loops
# ============================================================
section("Q4. Loops")

# a) Multiplication table of 7 using a for loop
print("a) Multiplication table of 7")
for i in range(1, 11):
    print(f"7 x {i} = {7 * i}")

# b) Sum of numbers from 1 to 100 divisible by both 3 and 5, using a while loop
print("\nb) Sum of numbers divisible by both 3 and 5")
number = 1
loop_total = 0
while number <= 100:
    if number % 3 == 0 and number % 5 == 0:
        loop_total += number
    number += 1
print("Sum:", loop_total)

# c) Star pattern using a nested loop
print("\nc) Pattern")
for row_number in range(1, 6):
    line = ""
    for _ in range(row_number):
        line += "*"
    print(line)


# ============================================================
# Q5. Basic Functions
# ============================================================
section("Q5. Basic Functions")


# a) BMI calculator
def calculate_bmi(weight_kg, height_m):
    bmi = round(weight_kg / height_m ** 2, 1)

    if bmi < 18.5:
        category = "Underweight"
    elif bmi < 25:
        category = "Normal"
    elif bmi < 30:
        category = "Overweight"
    else:
        category = "Obese"

    return bmi, category


print("a) BMI")
print(calculate_bmi(70, 1.75))
print(calculate_bmi(95, 1.68))


# b) Prime numbers
def is_prime(n):
    if n < 2:
        return False
    for divisor in range(2, int(n ** 0.5) + 1):
        if n % divisor == 0:
            return False
    return True


print("\nb) Prime numbers between 1 and 50")
primes = [n for n in range(1, 51) if is_prime(n)]
print(primes)


# ============================================================
# Q6. Advanced Functions
# ============================================================
section("Q6. Advanced Functions")


# a) **kwargs profile
def create_profile(**kwargs):
    kwargs.setdefault("name", "Anonymous")
    lines = []
    for key, value in kwargs.items():
        lines.append(f"{key}: {value}")
    return "\n".join(lines)


print("a) Profile")
print(create_profile(name="Alice", age=30, city="London", role="Developer"))
print()
print(create_profile(age=25))   # no name given, so it defaults to "Anonymous"

# b) Sort tuples by score (descending) using lambda and sorted()
students = [("Alice", 88), ("Bob", 95), ("Charlie", 72), ("Diana", 91)]
sorted_students = sorted(students, key=lambda student: student[0], reverse=True)
print("\nb) Sorted students:", sorted_students)


# c) Apply any number of functions in sequence
'''c) Write a function apply_operations(number, *operations) that takes a number and any number of functions as arguments, applies each function in sequence, and returns the final result.
Test with:
double = lambda x: x * 2
add_ten = lambda x: x + 10
square = lambda x: x ** 2
result = apply_operations(5, double, add_ten, square)  # ((5*2)+10)^2 = 400'''
def apply_operations(number, *operations):
    for operation in operations:
        number = operation(number)
    return number


double = lambda x: x * 2
add_ten = lambda x: x + 10
square = lambda x: x ** 2

result = apply_operations(5, double, add_ten, square)
print("\nc) Result:", result)   # ((5*2)+10)^2 = 400


# ============================================================
# Q7. Scope and Closures
# ============================================================
section("Q7. Scope and Closures")
'''Q7. Scope and Closures
Write a function make_counter(start=0) that returns two inner functions: increment() 
and get_count(). Each call to increment() should increase the counter by 1 and get_count() 
should return the current value. Demonstrate that two separate counters maintain independent state.
# Expected behaviour:
counter_a = make_counter()
counter_b = make_counter(10)
counter_a["increment"]()
counter_a["increment"]()
counter_b["increment"]()
print(counter_a["get_count"]())  # 2
print(counter_b["get_count"]())  # 11'''

def make_counter(start=0):
    count = start

    def increment():
        nonlocal count      
        count += 1

    def get_count():
        return count

    return {"increment": increment, "get_count": get_count}


counter_a = make_counter()
counter_b = make_counter(10)

counter_a["increment"]()
counter_a["increment"]()
counter_b["increment"]()

print(counter_a["get_count"]())   # 2
print(counter_b["get_count"]())   # 11


# ============================================================
# Q8. Lists and Tuples
# ============================================================
section("Q8. Lists and Tuples")

# a) List operations
numbers = [15, 8, 23, 4, 42, 16, 7, 35, 19, 11]

descending = sorted(numbers, reverse=True)
print("Sorted descending:", descending)
print("Original unchanged:", numbers)

ascending = sorted(numbers)
print("Second largest:", descending[1])
print("Second smallest:", ascending[1])

evens = [n for n in numbers if n % 2 == 0]
print("Even numbers:", evens)

even_odd = ["even" if n % 2 == 0 else "odd" for n in numbers]
print("Even or odd:", even_odd)


# b) Analyse scores
def analyse_scores(scores):
    highest = max(scores, key=lambda item: item[1])
    lowest = min(scores, key=lambda item: item[1])
    average = round(sum(score for _, score in scores) / len(scores), 1)
    return {"highest": highest, "lowest": lowest, "average": average}


scores = [("Alice", 88), ("Bob", 72), ("Charlie", 95), ("Diana", 64), ("Eve", 81)]
print("\nAnalysis:", analyse_scores(scores))

# c) Swap each tuple and keep only those with sum >= 10
pairs = [(3, 8), (1, 2), (7, 5), (4, 9), (2, 1)]
swapped = [(b, a) for a, b in pairs if a + b >= 10]
print("\nSwapped and filtered:", swapped)   # [(8, 3), (5, 7), (9, 4)]


# ============================================================
# Q9. Dictionaries and Sets
# ============================================================
section("Q9. Dictionaries and Sets")

# a) Order summary per product
orders = [
    {"product": "Laptop", "qty": 2, "price": 999.99},
    {"product": "Mouse", "qty": 5, "price": 29.99},
    {"product": "Laptop", "qty": 1, "price": 999.99},
    {"product": "Keyboard", "qty": 3, "price": 79.99},
    {"product": "Mouse", "qty": 2, "price": 29.99},
    {"product": "Monitor", "qty": 1, "price": 449.99},
    {"product": "Keyboard", "qty": 1, "price": 79.99},
]

summary = {}
for order in orders:
    name = order["product"]
    if name not in summary:
        summary[name] = {"total_qty": 0, "total_revenue": 0.0, "num_orders": 0}
    summary[name]["total_qty"] += order["qty"]
    summary[name]["total_revenue"] += order["qty"] * order["price"]
    summary[name]["num_orders"] += 1

print("a) Order summary")
for product, data in summary.items():
    print(f"{product}: qty={data['total_qty']}, "
          f"revenue=${data['total_revenue']:.2f}, orders={data['num_orders']}")

# b) Set operations
team_a = {"API Design", "Database", "ML Model", "Dashboard", "Auth System"}
team_b = {"Dashboard", "Mobile App", "API Design", "Chatbot", "Auth System"}

print("\nb) Set operations")
print("Both teams want:", team_a & team_b)
print("Only team A:", team_a - team_b)
print("Only team B:", team_b - team_a)
print("All projects:", team_a | team_b)
print("Exactly one team:", team_a ^ team_b)


# ============================================================
# Q10. Modules and Imports
# ============================================================
section("Q10. Modules and Imports")

# a) math and random
print("a) Random numbers")
values = [random.uniform(1.0, 100.0) for _ in range(10)]
for value in values:
    print(f"{value:.2f} -> ceiling: {math.ceil(value)}, floor: {math.floor(value)}")

mean = round(sum(values) / len(values), 2)
print("Mean:", mean)

# b) datetime
today = date.today()
print("\nb) Dates")
print("Today:", today.strftime("%d %B %Y"))

new_year = date(2027, 1, 1)
print("Days until New Year's Day 2027:", (new_year - today).days)

# Next 5 Mondays after today (Monday is weekday 0)
days_ahead = (0 - today.weekday()) % 7
if days_ahead == 0:
    days_ahead = 7   # if today is Monday, start from next Monday
first_monday = today + timedelta(days=days_ahead)
mondays = [first_monday + timedelta(weeks=i) for i in range(5)]

print("Next 5 Mondays:")
for monday in mondays:
    print(monday.strftime("%d/%m/%Y"))


# ============================================================
# Q11. Error Handling
# ============================================================
section("Q11. Error Handling")


def safe_calculator(expression_str):
    operations = {
        "+": lambda a, b: a + b,
        "-": lambda a, b: a - b,
        "*": lambda a, b: a * b,
        "/": lambda a, b: a / b,
        "//": lambda a, b: a // b,
        "%": lambda a, b: a % b,
        "**": lambda a, b: a ** b,
    }

    try:
        left, operator, right = expression_str.split()
        number1 = float(left)
        number2 = float(right)
        calc_result = operations[operator](number1, number2)
    except ValueError:
        print(f'Error: "{expression_str}" is not valid. Use the format: number operator number')
    except ZeroDivisionError:
        print("Error: Division by zero is not allowed.")
    except KeyError:
        print(f'Error: Unsupported operator "{operator}". Use one of: + - * / // % **')
    else:
        print(f"{expression_str} = {calc_result}")
    finally:
        print("Calculation attempted.")


for expression in ["10 + 5", "20 / 0", "abc * 2", "8 ^ 3"]:
    safe_calculator(expression)
    print()


# ============================================================
# Q12. File Handling
# ============================================================
section("Q12. File Handling")

# Save the files next to this script
folder = Path(__file__).parent
json_path = folder / "employees.json"
csv_path = folder / "employees.csv"

employees = [
    {"name": "Alice", "department": "Engineering", "salary": 65000},
    {"name": "Bob", "department": "Marketing", "salary": 48000},
    {"name": "Charlie", "department": "Engineering", "salary": 72000},
    {"name": "Diana", "department": "Finance", "salary": 55000},
    {"name": "Eve", "department": "Marketing", "salary": 51000},
]

# a) Save the list to employees.json
try:
    with open(json_path, "w") as json_file:
        json.dump(employees, json_file, indent=4)
    print("a) Saved employees.json")
except OSError as error:
    print("Could not write JSON file:", error)

# b) Read the JSON back and write employees.csv with headers
try:
    with open(json_path, "r") as json_file:
        json_data = json.load(json_file)

    with open(csv_path, "w", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=["name", "department", "salary"])
        writer.writeheader()
        writer.writerows(json_data)
    print("b) Saved employees.csv")
except (OSError, json.JSONDecodeError) as error:
    print("Could not convert JSON to CSV:", error)

# c) Read the CSV and print a summary
try:
    with open(csv_path, "r", newline="") as csv_file:
        rows = list(csv.DictReader(csv_file))

    total_employees = len(rows)
    average_salary = sum(float(row["salary"]) for row in rows) / total_employees

    department_totals = {}
    for row in rows:
        department = row["department"]
        department_totals[department] = department_totals.get(department, 0) + float(row["salary"])

    top_department = max(department_totals, key=department_totals.get)

    print("\nc) Summary")
    print("Total employees:", total_employees)
    print(f"Average salary: {average_salary:.2f}")
    print(f"Highest total salary department: {top_department} ({department_totals[top_department]:.0f})")
except (OSError, KeyError, ZeroDivisionError) as error:
    print("Could not read the CSV file:", error)
