import os, secrets
from datetime import datetime, timezone
from functools import wraps

from bson import ObjectId
from flask import Flask, jsonify, request, session
from pymongo import MongoClient
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__, static_url_path="")
# Set SECRET_KEY to keep users logged in after a restart
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

db = MongoClient("mongodb://localhost:27017")["notes_app"]
db.users.create_index("username", unique=True)


def body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def text(data, key):
    return str(data.get(key, "")).strip()


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return jsonify(error="Please log in."), 401
        return view(*args, **kwargs)
    return wrapper


@app.get("/")
def home():
    return app.send_static_file("index.html")


@app.post("/api/register")
def register():
    data = body()
    username, password = text(data, "username").lower(), str(data.get("password", ""))
    if len(username) < 3 or len(password) < 6:
        return jsonify(error="Username needs 3+ characters, password 6+."), 400
    if db.users.find_one({"username": username}):
        return jsonify(error="That username is taken."), 409
    user = db.users.insert_one(
        {"username": username, "password": generate_password_hash(password)})
    session["user_id"] = str(user.inserted_id)
    return jsonify(username=username), 201


@app.post("/api/login")
def login():
    data = body()
    user = db.users.find_one({"username": text(data, "username").lower()})
    if not user or not check_password_hash(user["password"], str(data.get("password", ""))):
        return jsonify(error="Wrong username or password."), 401
    session["user_id"] = str(user["_id"])
    return jsonify(username=user["username"])


@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify(ok=True)


@app.get("/api/me")
@login_required
def me():
    user = db.users.find_one({"_id": ObjectId(session["user_id"])})
    if not user:
        session.clear()
        return jsonify(error="Please log in."), 401
    return jsonify(username=user["username"])


@app.get("/api/notes")
@login_required
def list_notes():
    notes = db.notes.find({"user_id": session["user_id"]}).sort("created", -1)
    return jsonify([{"id": str(n["_id"]), "title": n["title"], "content": n["content"]}
                    for n in notes])


@app.post("/api/notes")
@login_required
def add_note():
    data = body()
    title, content = text(data, "title"), text(data, "content")
    if not title and not content:
        return jsonify(error="Write a title or some text first."), 400
    db.notes.insert_one({"user_id": session["user_id"], "title": title,
                         "content": content, "created": datetime.now(timezone.utc)})
    return jsonify(ok=True), 201


@app.delete("/api/notes/<note_id>")
@login_required
def delete_note(note_id):
    if not ObjectId.is_valid(note_id):
        return jsonify(error="Note not found."), 404
    result = db.notes.delete_one(
        {"_id": ObjectId(note_id), "user_id": session["user_id"]})
    if not result.deleted_count:
        return jsonify(error="Note not found."), 404
    return jsonify(ok=True)


if __name__ == "__main__":
    app.run(debug=True)
