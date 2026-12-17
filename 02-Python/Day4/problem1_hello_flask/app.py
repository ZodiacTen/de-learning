# Problem 1: Hello Flask - Basic Routes & Responses
# Author: Visakh
'''
Problem 1: Hello Flask — Basic Routes & Responses
Create a Flask application with multiple routes that return different types of responses.
Requirements:
1.  Create a Flask app in a file called app.py
2.  Implement the following routes:
    ◦ GET / — Returns a JSON welcome message: {"message": "Welcome to the Flask API!", "version": "1.0"}
    ◦ GET /about — Returns JSON with your name and the course name: {"developer": "Your Name", "course": "Python Fundamentals"}
    ◦ GET /greet/<name> — Returns a personalized greeting: {"greeting": "Hello, <name>! Welcome to our API."}
    ◦ GET /square/<int:number> — Returns the square of the number: {"number": 5, "square": 25}
    ◦ GET /status — Returns the API status with a request count (use a global variable that increments on every request to this endpoint): {"status": "running", "request_count": 1}
3.  Use jsonify() for all JSON responses
4.  Set appropriate HTTP status codes (200 for success)
5.  Add a route GET /health that returns status code 200 with {"healthy": true}
'''
#Test your code:
# Run your Flask app, then test with these curl commands:

# Terminal 1: python app.py
# Terminal 2:
# curl http://127.0.0.1:5000/
# curl http://127.0.0.1:5000/about
# curl http://127.0.0.1:5000/greet/Aarav
# curl http://127.0.0.1:5000/square/7
# curl http://127.0.0.1:5000/status
# curl http://127.0.0.1:5000/status  (request_count should now be 2)
# curl http://127.0.0.1:5000/health


from flask import Flask, jsonify

app = Flask(__name__)

# Global counter: increment by 1 every time 
request_count = 0


@app.route("/")
def home():
    return jsonify({"message": "Welcome to the Flask API!", "version": "1.0"}), 200


@app.route("/about")
def about():
    return jsonify({"developer": "Visakh", "course": "Python Fundamentals"}), 200


@app.route("/greet/<name>")
def greet(name):
    return jsonify({"greeting": f"Hello, {name}! Welcome to our API."}), 200


@app.route("/square/<int:number>")
def square(number):
    return jsonify({"number": number, "square": number ** 2}), 200


@app.route("/status")
def status():
    global request_count          # needed so we change the global variable
    request_count += 1
    return jsonify({"status": "running", "request_count": request_count}), 200


@app.route("/health")
def health():
    return jsonify({"healthy": True}), 200


if __name__ == "__main__":
    app.run(debug=True, port=5000)
