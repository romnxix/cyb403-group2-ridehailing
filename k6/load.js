import http from 'k6/http';
import { check, sleep } from 'k6';

const BASE = 'http://192.168.56.10';
const spike = __ENV.MODE === 'spike';

export const options = {
  stages: spike
    ? [{ duration: '30s', target: 20 }, { duration: '20s', target: 200 },
       { duration: '1m', target: 200 }, { duration: '20s', target: 0 }]
    : [{ duration: '30s', target: 20 }, { duration: '2m', target: 20 },
       { duration: '20s', target: 0 }],
  thresholds: {
    http_req_failed: ['rate<0.01'],
    http_req_duration: ['p(95)<300', 'p(99)<800'],
    http_reqs: ['rate>20'],
    'http_req_duration{name:location}': ['p(95)<300'],
    'http_req_duration{name:ride_hit}': ['p(95)<300'],
    'http_req_duration{name:ride_miss}': ['p(95)<300'],
    'http_req_duration{name:history}': ['p(95)<300'],
  },
};

function params(name, token) {
  const headers = { 'Content-Type': 'application/json' };
  if (token) headers.Authorization = `Bearer ${token}`;
  return { headers, tags: { name } };
}

function makeUser(role, i) {
  const account = { username: `k6_${role}_${Date.now()}_${i}`,
                    password: 'LoadTest-pass-1', role };
  const id = http.post(`${BASE}/register`, JSON.stringify(account), params('setup')).json('id');
  const token = http.post(`${BASE}/login`, JSON.stringify(account), params('setup')).json('token');
  return { id, token };
}

export function setup() {
  const drivers = [];
  const riders = [];
  for (let i = 0; i < 20; i++) {
    const d = makeUser('driver', i);
    http.put(`${BASE}/drivers/${d.id}/status`,
             JSON.stringify({ status: 'available' }), params('setup', d.token));
    drivers.push(d);
  }
  for (let i = 0; i < 5; i++) riders.push(makeUser('rider', i));
  return { drivers, riders };
}

export default function (data) {
  const driver = data.drivers[__VU % data.drivers.length];
  const rider = data.riders[__VU % data.riders.length];
  const roll = Math.random();
  const lat = 7.77 + Math.random() / 100;
  const lon = 4.56 + Math.random() / 100;
  let res;

  if (roll < 0.90) {
    res = http.post(`${BASE}/drivers/${driver.id}/location`,
                    JSON.stringify({ lat, lon }), params('location', driver.token));
  } else if (roll < 0.94) {
    res = http.get(`${BASE}/drivers/nearby?lat=7.77&lon=4.56`, params('nearby', rider.token));
  } else if (roll < 0.97) {
    res = http.get(`${BASE}/rides`, params('history', rider.token));
  } else {
    const trip = { pickup_lat: lat, pickup_lon: lon, dropoff_lat: 7.79, dropoff_lon: 4.58 };
    const id = http.post(`${BASE}/rides`, JSON.stringify(trip),
                         params('ride_create', rider.token)).json('ride_id');
    http.get(`${BASE}/rides/${id}`, params('ride_miss', rider.token));
    res = http.get(`${BASE}/rides/${id}`, params('ride_hit', rider.token));
  }
  check(res, { 'status ok': (r) => r.status < 300 });
  sleep(0.5);
}