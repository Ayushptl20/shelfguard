import os
import secrets
from datetime import date
from pathlib import Path

from bson import ObjectId
from flask import Flask, jsonify, redirect, render_template, request, session, url_for
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
client = MongoClient(os.getenv("MONGO_URI", "mongodb://127.0.0.1:27017"),
                     serverSelectionTimeoutMS=3000)
batches = client.shelfguard.batches
users = client.shelfguard.users
SOON_DAYS = 7

# keeps logins valid across restarts; never share this file
key_file = Path(__file__).with_name(".secret_key")
if not key_file.exists():
    key_file.write_text(secrets.token_hex(32))
app.secret_key = key_file.read_text()
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"


@app.before_request
def require_login():
    if request.endpoint in ("login", "register", "static") or "user_id" in session:
        return
    if request.path.startswith("/api/"):
        return jsonify(error="Please log in."), 401
    return redirect(url_for("login"))


def owner():
    return ObjectId(session["user_id"])


def start_session(user_id):
    session.clear()
    session["user_id"] = str(user_id)
    return redirect(url_for("index"))


@app.route("/register", methods=["GET", "POST"])
def register():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")
        if len(username) < 3 or len(password) < 8:
            error = "Username needs 3+ characters and password 8+."
        elif password != request.form.get("confirm"):
            error = "Passwords do not match."
        else:
            users.create_index("username", unique=True)
            try:
                user_id = users.insert_one({
                    "username": username,
                    "password": generate_password_hash(password),
                }).inserted_id
            except DuplicateKeyError:
                error = "That username is taken."
            else:
                # the first account takes over stock saved before logins existed
                if users.count_documents({}) == 1:
                    batches.update_many({"owner": {"$exists": False}},
                                        {"$set": {"owner": user_id}})
                return start_session(user_id)
    return render_template("auth.html", register=True, error=error)


@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        user = users.find_one({"username": request.form.get("username", "").strip().lower()})
        if user and check_password_hash(user["password"], request.form.get("password", "")):
            return start_session(user["_id"])
        error = "Wrong username or password."
    return render_template("auth.html", register=False, error=error)


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


def serialize(doc):
    days = (date.fromisoformat(doc["expiry_date"]) - date.today()).days
    status = "expired" if days < 0 else "soon" if days <= SOON_DAYS else "safe"
    doc["id"] = str(doc.pop("_id"))
    doc.pop("owner", None)
    return {**doc, "days_left": days, "status": status}


def parse_quantity(value):
    qty = int(str(value))
    if qty < 0:
        raise ValueError
    return qty


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/batches")
def list_batches():
    # ISO dates sort correctly as text, so soonest expiry comes first
    return jsonify([serialize(d) for d in batches.find({"owner": owner()}).sort("expiry_date", 1)])


@app.post("/api/batches")
def add_batch():
    data = request.get_json(silent=True) or {}
    try:
        doc = {k: str(data.get(k, "")).strip()
               for k in ("name", "category", "supplier", "purchase_date", "expiry_date")}
        if not doc["name"] or not doc["category"]:
            return jsonify(error="Enter a product name and category."), 400
        doc["quantity"] = parse_quantity(data.get("quantity"))
        bought = date.fromisoformat(doc["purchase_date"])
        expiry = date.fromisoformat(doc["expiry_date"])
    except ValueError:
        return jsonify(error="Check the quantity (0 or more) and both dates."), 400
    if expiry < bought:
        return jsonify(error="Expiry date is before the purchase date."), 400
    doc["purchase_date"], doc["expiry_date"] = bought.isoformat(), expiry.isoformat()
    doc["owner"] = owner()
    batches.insert_one(doc)
    return jsonify(serialize(doc)), 201


@app.patch("/api/batches/<batch_id>")
def update_quantity(batch_id):
    data = request.get_json(silent=True) or {}
    try:
        qty = parse_quantity(data.get("quantity"))
    except ValueError:
        return jsonify(error="Quantity must be a whole number, 0 or more."), 400
    if not ObjectId.is_valid(batch_id) or not batches.update_one(
            {"_id": ObjectId(batch_id), "owner": owner()}, {"$set": {"quantity": qty}}).matched_count:
        return jsonify(error="Batch not found."), 404
    return jsonify(ok=True)


@app.delete("/api/batches/<batch_id>")
def delete_batch(batch_id):
    if not ObjectId.is_valid(batch_id) or not batches.delete_one(
            {"_id": ObjectId(batch_id), "owner": owner()}).deleted_count:
        return jsonify(error="Batch not found."), 404
    return jsonify(ok=True)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
