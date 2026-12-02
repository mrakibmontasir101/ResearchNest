"""ResearchNest load test (Python standard library only, nothing to install).

Simulates N users who each keep using the site: health check, professor search,
and keyword search, with a short think time between requests.
Reports throughput, median and 95th percentile response time, and error rate.

Usage:
    python load_test.py https://researchnest-v677.onrender.com 50 60
    (site, number of simultaneous users, seconds to run)
Wake the free server first by opening the site in a browser.
"""
import random
import statistics
import sys
import threading
import time
import urllib.request

BASE = sys.argv[1].rstrip('/') if len(sys.argv) > 1 else 'http://127.0.0.1:8000'
USERS = int(sys.argv[2]) if len(sys.argv) > 2 else 20
SECONDS = int(sys.argv[3]) if len(sys.argv) > 3 else 60
PATHS = ['/api/health', '/api/records?type=Professor', '/api/records?q=learning', '/api/records?type=Paper&q=detection']

times, errors, lock = [], [0], threading.Lock()
stop_at = time.time() + SECONDS


def user():
    while time.time() < stop_at:
        path = random.choice(PATHS)
        start = time.time()
        try:
            with urllib.request.urlopen(BASE + path, timeout=30) as response:
                response.read()
            with lock:
                times.append(time.time() - start)
        except Exception:
            with lock:
                errors[0] += 1
        time.sleep(random.uniform(1, 3))  # think time, like a real person reading the page


print(f'Testing {BASE} with {USERS} simultaneous users for {SECONDS} seconds...')
threads = [threading.Thread(target=user) for _ in range(USERS)]
for t in threads:
    t.start()
for t in threads:
    t.join()

total = len(times) + errors[0]
if not times:
    print('No successful requests. Is the site awake?')
    sys.exit(1)
ordered = sorted(times)
p95 = ordered[int(0.95 * (len(ordered) - 1))]
print(f'Requests:          {total}')
print(f'Throughput:        {total / SECONDS:.1f} requests per second')
print(f'Median response:   {statistics.median(times) * 1000:.0f} ms')
print(f'95th percentile:   {p95 * 1000:.0f} ms')
print(f'Error rate:        {100 * errors[0] / total:.1f}%')
print('Target (SRS NFR-PERF-01): 95th percentile under 2000 ms with 50 users, errors under 1%.')
