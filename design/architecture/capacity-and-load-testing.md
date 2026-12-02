# Capacity estimate and load testing

## 1. How many users at the same time?
We estimate peak **concurrent** users with Little's law: concurrent users = arrivals per minute × average visit length in minutes.

| Assumption (first year) | Value |
| --- | --- |
| Visitors per day | 2,000 |
| Share arriving in the busiest hour | 20% (400 users, about 6.7 per minute) |
| Average visit length | 10 minutes |
| **Peak concurrent users** | **6.7 × 10 ≈ 67** |

The SRS target for the demonstration version is **50 concurrent users** with search and profile requests under 2 seconds at the 95th percentile (NFR-PERF-01). During the class demo we expect about 20 to 40 users.

## 2. How do we know?
1. **Before launch:** the estimate above, based on our target users.
2. **Load testing:** `implementation/tests/load_test.py` (Python standard library) simulates many users at once against the live server and measures response times and errors.
3. **After launch:** server logs and analytics show real traffic.

## 3. How do we handle it?
- Search runs on our own database and a prepared index, never one OpenAlex call per result.
- Pagination and database indexes on frequently filtered fields.
- Caching of popular pages.
- Stateless backend: more copies can run behind a load balancer, and the platform can add copies automatically.
- CDN for frontend files.
- Background worker for imports, emails and reminders.
- Rate limiting against abuse.

## 4. Load-test results (live server, December 2, 2026)

Server: Render.com free plan (very small CPU share), one Docker container, managed PostgreSQL. Each simulated user repeats health check, professor search and keyword search with 1 to 3 seconds of think time, for 60 seconds.

| Version | Simulated users | Median response | 95th percentile | Error rate | Result |
| --- | --- | --- | --- | --- | --- |
| Before fix | 20 | 5,776 ms | 7,145 ms | 51.4% | Failed |
| After fix | 20 | 331 ms | 1,378 ms | 0% | Meets target |
| After fix | 50 | 1,200 ms | 2,251 ms | 0% | No errors; 95th percentile slightly above the 2 s target |

**What we found:** every search request rebuilt the full list of professors, labs, universities, papers and positions from the database. On the small free server this used more CPU than available, so requests queued and half of them failed.

**What we changed:** the record list is now cached in memory and cleared automatically when data changes; only each user's personal match score is calculated per request. This uses about 9 times less CPU per request. The server runs as one process with 8 threads so all requests share the cache.

**Next steps for more users:** run more copies of the stateless backend or use a larger instance, paginate search results, and move imports to a background worker.
