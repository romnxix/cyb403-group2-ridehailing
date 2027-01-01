import pymysql
from flask import Blueprint, json, jsonify, request
from redis.exceptions import RedisError

from driver_routes import current_user
from redis_client import get_redis, load_env

rides_bp = Blueprint("rides", __name__)

TABLE = """CREATE TABLE IF NOT EXISTS ride_requests (
    id INT AUTO_INCREMENT PRIMARY KEY,
    rider_id INT NOT NULL,
    pickup_lat DOUBLE NOT NULL,
    pickup_lon DOUBLE NOT NULL,
    dropoff_lat DOUBLE NOT NULL,
    dropoff_lon DOUBLE NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'requested',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX (rider_id)
)"""


def query(sql, args=()):
    env = load_env()
    conn = pymysql.connect(
        host=env["RIDES_DB_HOST"], user=env["RIDES_DB_USER"],
        password=env["RIDES_DB_PASSWORD"], database=env["RIDES_DB_NAME"],
        autocommit=True, connect_timeout=3,
        cursorclass=pymysql.cursors.DictCursor,
    )
    try:
        with conn.cursor() as cur:
            cur.execute(TABLE)
            cur.execute(sql, args)
            return cur.fetchall(), cur.lastrowid
    finally:
        conn.close()


@rides_bp.route("/rides", methods=["POST"])
def request_ride():
    user = current_user()
    if user is None:
        return jsonify(error="login required"), 401
    if user["role"] != "rider":
        return jsonify(error="riders only"), 403
    body = request.get_json(silent=True) or {}
    try:
        points = [float(body[k]) for k in
                  ("pickup_lat", "pickup_lon", "dropoff_lat", "dropoff_lon")]
    except (KeyError, TypeError, ValueError):
        return jsonify(error="pickup and dropoff numbers required"), 400
    if not all(-180 <= p <= 180 for p in points):
        return jsonify(error="coordinates out of range"), 400
    _, ride_id = query(
        "INSERT INTO ride_requests (rider_id, pickup_lat, pickup_lon, "
        "dropoff_lat, dropoff_lon) VALUES (%s, %s, %s, %s, %s)",
        [user["id"], *points])
    return jsonify(ride_id=ride_id, status="requested"), 201


@rides_bp.route("/rides", methods=["GET"])
def ride_history():
    user = current_user()
    if user is None:
        return jsonify(error="login required"), 401
    rows, _ = query("SELECT * FROM ride_requests WHERE rider_id=%s "
                    "ORDER BY id DESC LIMIT 20", [user["id"]])
    return jsonify(rides=list(rows)), 200


@rides_bp.route("/rides/<int:ride_id>", methods=["GET"])
def one_ride(ride_id):
    user = current_user()
    if user is None:
        return jsonify(error="login required"), 401

    key = f"ride:{ride_id}"
    ride = None
    try:
        cached = get_redis().get(key)
        if cached:
            ride = json.loads(cached)
    except RedisError:
        pass  # Redis is down: use the database

    source = "hit"
    if ride is None:
        source = "miss"
        rows, _ = query("SELECT * FROM ride_requests WHERE id=%s", [ride_id])
        if not rows:
            return jsonify(error="not found"), 404
        ride = rows[0]
        try:
            get_redis().setex(key, 30, json.dumps(ride))
        except RedisError:
            pass

    # Ownership check applies to cached data too
    if str(ride["rider_id"]) != user["id"]:
        return jsonify(error="forbidden"), 403
    response = jsonify(ride)
    response.headers["X-Cache"] = source
    return response, 200