import datetime
import jwt
import pymysql
from flask import Flask, jsonify, request
from werkzeug.security import generate_password_hash, check_password_hash


def load_config():
    cfg = {}
    with open("/etc/ridehail.env") as f:
        for line in f:
            line = line.strip()
            if line and "=" in line:
                k, v = line.split("=", 1)
                cfg[k] = v
    return cfg


CFG = load_config()
app = Flask(__name__)


def db():
    return pymysql.connect(
        host=CFG["DB_HOST"], user=CFG["DB_USER"],
        password=CFG["DB_PASSWORD"], database=CFG["DB_NAME"],
        cursorclass=pymysql.cursors.DictCursor, autocommit=True,
    )


def make_token(user_id, role):
    payload = {
        "sub": str(user_id),
        "role": role,
        "exp": datetime.datetime.utcnow() + datetime.timedelta(hours=2),
    }
    return jwt.encode(payload, CFG["SECRET_KEY"], algorithm="HS256")


def current_user():
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return None
    try:
        data = jwt.decode(header[7:], CFG["SECRET_KEY"], algorithms=["HS256"])
        return {"id": int(data["sub"]), "role": data["role"]}
    except Exception:
        return None


@app.route("/health")
def health():
    return jsonify(status="ok")


@app.route("/register", methods=["POST"])
def register():
    body = request.get_json(silent=True) or {}
    username = body.get("username", "").strip()
    password = body.get("password", "")
    role = body.get("role", "rider")
    if not username or len(password) < 6 or role not in ("rider", "driver"):
        return jsonify(error="invalid input"), 400
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM users WHERE username=%s", (username,))
            if cur.fetchone():
                return jsonify(error="username taken"), 409
            cur.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (%s,%s,%s)",
                (username, generate_password_hash(password), role),
            )
            user_id = cur.lastrowid
            if role == "driver":
                cur.execute("INSERT INTO drivers (user_id) VALUES (%s)", (user_id,))
        return jsonify(id=user_id, username=username, role=role), 201
    finally:
        conn.close()


@app.route("/login", methods=["POST"])
def login():
    body = request.get_json(silent=True) or {}
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, password_hash, role FROM users WHERE username=%s",
                (body.get("username", ""),),
            )
            row = cur.fetchone()
    finally:
        conn.close()
    if not row or not check_password_hash(row["password_hash"], body.get("password", "")):
        return jsonify(error="bad credentials"), 401
    return jsonify(token=make_token(row["id"], row["role"]))


@app.route("/me")
def me():
    user = current_user()
    if not user:
        return jsonify(error="unauthorized"), 401
    return jsonify(user)
from driver_routes import drivers_bp
app.register_blueprint(drivers_bp)
from ride_routes import rides_bp
app.register_blueprint(rides_bp)