from redis.sentinel import Sentinel


# Read the settings that Ansible writes on the web VM
def load_env(path="/etc/ridehail.env"):
    values = {}
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip('"').strip("'")
    return values


# Ask the Sentinels for the current master and connect to it
def get_redis():
    env = load_env()
    nodes = []
    for item in env["REDIS_SENTINELS"].split(","):
        host, port = item.split(":")
        nodes.append((host, int(port)))
    sentinel = Sentinel(nodes, socket_timeout=0.5)
    return sentinel.master_for(
        "mymaster",
        password=env["REDIS_SENTINEL_PASSWORD"],
        socket_timeout=0.5,
        decode_responses=True,
    )