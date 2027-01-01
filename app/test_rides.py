import json
import secrets
import urllib.error
import urllib.request


def call(method, path, body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request("http://127.0.0.1" + path, data=data,
                                 headers=headers, method=method)
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:200]


def make_rider():
    account = {"username": "rdr_" + secrets.token_hex(3),
               "password": secrets.token_hex(8), "role": "rider"}
    call("POST", "/register", account)
    return call("POST", "/login", account)[1]["token"]


a, b = make_rider(), make_rider()
trip = {"pickup_lat": 7.77, "pickup_lon": 4.56,
        "dropoff_lat": 7.78, "dropoff_lon": 4.57}
status, data = call("POST", "/rides", trip, a)
print("A requests ride (want 201):", status, data)
ride = data["ride_id"]
print("A reads it      (want 200):", call("GET", f"/rides/{ride}", token=a)[0])
print("B reads it      (want 403):", call("GET", f"/rides/{ride}", token=b)[0])
print("No token        (want 401):", call("GET", "/rides")[0])
print("B history count (want 0):", len(call("GET", "/rides", token=b)[1]["rides"]))