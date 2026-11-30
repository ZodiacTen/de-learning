## 1) Write a script that declares variables of each type (int, float, str, bool), performs arithmetic operations, and prints formatted output using f-strings.

# Variables of each type
age = 30                 # int
price = 49.99            # float
name = "Visakh"          # str
is_trainee = True        # bool

# Arithmetic operations
a = 10
b = 3
print(f"{a} + {b} = {a + b}")        # Addition        -> 10 + 3 = 13
print(f"{a} - {b} = {a - b}")        # Subtraction     -> 10 - 3 = 7
print(f"{a} * {b} = {a * b}")        # Multiplication  -> 10 * 3 = 30
print(f"{a} / {b} = {a / b:.2f}")    # Division        -> 10 / 3 = 3.33
print(f"{a} // {b} = {a // b}")      # Floor division  -> 10 // 3 = 3
print(f"{a} % {b} = {a % b}")        # Modulus         -> 10 % 3 = 1
print(f"{a} ** {b} = {a ** b}")      # Exponent        -> 10 ** 3 = 1000

# Formatted output
print(f"Name: {name}")                       # Name: Visakh
print(f"Age: {age}")                         # Age: 30
print(f"Price: £{price:.2f}")                # Price: £49.99
print(f"Trainee: {is_trainee}")              # Trainee: True
print(f"Next year {name} will be {age + 1}") # Next year Visakh will be 31

## 2) Implement a function that accepts two numbers and returns their sum, difference, product, and quotient as a tuple — call it with at least three different input pairs.

def calculate(x, y):
    total = x + y                # Addition
    difference = x - y           # Subtraction
    product = x * y              # Multiplication

    if y == 0:
        quotient = None          # Division by zero is not possible
    else:
        quotient = x / y         # Division

    return total, difference, product, quotient


# Ask for three different pairs of numbers
for i in range(3):
    print(f"Pair {i + 1}")
    first = float(input("Enter the first number: "))
    second = float(input("Enter the second number: "))

    result = calculate(first, second)      # result is a tuple

    print(f"Result tuple: {result}")
    print(f"Sum: {result[0]}")
    print(f"Difference: {result[1]}")
    print(f"Product: {result[2]}")
    print(f"Quotient: {result[3]}")
    print()

# Pair 1: inputs 10 and 5
# Result tuple: (15.0, 5.0, 50.0, 2.0)

# Pair 2: inputs 7 and 2
# Result tuple: (9.0, 5.0, 14.0, 3.5)

# Pair 3: inputs 8 and 0
# Result tuple: (8.0, 8.0, 0.0, None)

## 3) Use a for loop with range() to generate a multiplication table (1–10) and print it in a formatted grid.
# Header row

for row in range(1, 11):
    for col in range(1, 11):
        print(row * col, end="\t")    # tab keeps columns apart
    print()                           # new line after each row

## 4) Write a temperature converter that reads a value and unit (C/F) and uses if/elif/else to convert and display the result.

value = float(input("Enter the temperature value: "))
unit = input("Enter the unit (C or F): ").strip().upper()

if unit == "C":
    result = (value * 9 / 5) + 32
    print(f"{value:.1f}°C = {result:.1f}°F")
elif unit == "F":
    result = (value - 32) * 5 / 9
    print(f"{value:.1f}°F = {result:.1f}°C")
else:
    print("Invalid unit. Please enter C or F.")