import json
import secrets
import urllib.error
import urllib.request

BASE = "http://127.0.0.1"


def call(method, path, body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:200]


def make_driver():
    account = {
        "username": "drv_" + secrets.token_hex(3),
        "password": secrets.token_hex(8),
        "role": "driver",
    }
    print("register:", call("POST", "/register", account)[0])
    status, data = call("POST", "/login", account)
    token = data.get("token") or data.get("access_token")
    me = call("GET", "/me", token=token)[1]
    user = me.get("user") if isinstance(me.get("user"), dict) else me
    return token, user.get("id") or user.get("user_id") or user.get("sub")


token_a, id_a = make_driver()
token_b, id_b = make_driver()
spot = {"lat": 7.77, "lon": 4.56}

print("A updates A (want 200):", call("POST", f"/drivers/{id_a}/location", spot, token_a))
print("A updates B (want 403):", call("POST", f"/drivers/{id_b}/location", spot, token_a))
print("No token   (want 401):", call("POST", f"/drivers/{id_a}/location", spot))
busy = {"status": "busy"}
print("A sets own status (want 200):", call("PUT", f"/drivers/{id_a}/status", busy, token_a))
print("A sets B status   (want 403):", call("PUT", f"/drivers/{id_b}/status", busy, token_a))
print("No token          (want 401):", call("PUT", f"/drivers/{id_a}/status", busy))
print("Bad value         (want 400):", call("PUT", f"/drivers/{id_a}/status", {"status": "x"}, token_a))
near = "/drivers/nearby?lat=7.77&lon=4.56"


def listed():
    return id_a in [d["driver_id"] for d in call("GET", near, token=token_b)[1]["drivers"]]


call("PUT", f"/drivers/{id_a}/status", {"status": "available"}, token_a)
call("POST", f"/drivers/{id_a}/location", spot, token_a)
print("Available A listed (want True):", listed())
call("PUT", f"/drivers/{id_a}/status", {"status": "busy"}, token_a)
print("Busy A listed      (want False):", listed())
print("No token           (want 401):", call("GET", near))