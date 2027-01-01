from flask import Blueprint, current_app, jsonify, request
from redis.exceptions import RedisError

from redis_client import get_redis

drivers_bp = Blueprint("drivers", __name__)
TTL_SECONDS = 30


# Use the existing /me endpoint to find out who owns the token
def current_user():
    header = request.headers.get("Authorization", "")
    resp = current_app.test_client().get("/me", headers={"Authorization": header})
    if resp.status_code != 200:
        return None
    data = resp.get_json() or {}
    user = data.get("user") if isinstance(data.get("user"), dict) else data
    uid = user.get("id") or user.get("user_id") or user.get("sub")
    return {"id": str(uid), "role": user.get("role")}


@drivers_bp.route("/drivers/<int:driver_id>/location", methods=["POST"])
def update_location(driver_id):
    user = current_user()
    if user is None:
        return jsonify(error="login required"), 401
    # Ownership check: a driver may only update their own location
    if user["id"] != str(driver_id) or user["role"] not in (None, "driver"):
        return jsonify(error="forbidden"), 403

    body = request.get_json(silent=True) or {}
    try:
        lat = float(body["lat"])
        lon = float(body["lon"])
    except (KeyError, TypeError, ValueError):
        return jsonify(error="lat and lon must be numbers"), 400
    if not (-85 <= lat <= 85 and -180 <= lon <= 180):
        return jsonify(error="lat or lon out of range"), 400

    try:
        r = get_redis()
        r.execute_command("GEOADD", "drivers:geo", lon, lat, driver_id)
        # This key expires, so stale drivers can be ignored later
        r.setex(f"driver:{driver_id}:location", TTL_SECONDS, f"{lat},{lon}")
    except RedisError:
        return jsonify(error="cache unavailable, retry"), 503
    return jsonify(driver_id=driver_id, ttl=TTL_SECONDS), 200

@drivers_bp.route("/drivers/<int:driver_id>/status", methods=["PUT"])
def update_status(driver_id):
    user = current_user()
    if user is None:
        return jsonify(error="login required"), 401
    if user["id"] != str(driver_id) or user["role"] != "driver":
        return jsonify(error="forbidden"), 403

    body = request.get_json(silent=True) or {}
    status = body.get("status")
    if status not in ("available", "busy"):
        return jsonify(error="status must be available or busy"), 400

    try:
        get_redis().set(f"driver:{driver_id}:status", status)
    except RedisError:
        return jsonify(error="cache unavailable, retry"), 503
    return jsonify(driver_id=driver_id, status=status), 200

@drivers_bp.route("/drivers/nearby", methods=["GET"])
def nearby_drivers():
    if current_user() is None:
        return jsonify(error="login required"), 401
    try:
        lat = float(request.args["lat"])
        lon = float(request.args["lon"])
    except (KeyError, ValueError):
        return jsonify(error="lat and lon must be numbers"), 400
    if not (-85 <= lat <= 85 and -180 <= lon <= 180):
        return jsonify(error="lat or lon out of range"), 400

    found = []
    try:
        r = get_redis()
        matches = r.georadius("drivers:geo", lon, lat, 5, unit="km",
                              withdist=True, sort="ASC")
        for driver_id, distance in matches:
            fresh = r.exists(f"driver:{driver_id}:location")
            status = r.get(f"driver:{driver_id}:status")
            if fresh and status == "available":
                found.append({"driver_id": int(driver_id), "km": distance})
            if len(found) == 5:
                break
    except RedisError:
        return jsonify(error="cache unavailable, retry"), 503
    return jsonify(drivers=found), 200