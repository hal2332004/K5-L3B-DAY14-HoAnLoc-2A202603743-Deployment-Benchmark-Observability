# Deployment Information

## Public URL
https://k5-l3b-day14-hoanloc-2a202603743.onrender.com

## Platform
Render (Web Service `Docker` từ thư mục `06-lab-complete/` + Render Key Value / Redis, region Singapore)

## Test Commands

### Health & Readiness Check
```bash
curl -sS -o /dev/null -w '%{http_code}\n' "https://k5-l3b-day14-hoanloc-2a202603743.onrender.com/health"
# Expected: 200

curl -sS -o /dev/null -w '%{http_code}\n' "https://k5-l3b-day14-hoanloc-2a202603743.onrender.com/ready"
# Expected: 200
```

### API Test (without API Key — expected 401)
```bash
curl -sS -o /dev/null -w '%{http_code}\n' -X POST \
  "https://k5-l3b-day14-hoanloc-2a202603743.onrender.com/ask" \
  -H "Content-Type: application/json" \
  -d '{"question": "Hello"}'
# Expected: 401
```

### API Test (with API Key — expected 200)
```bash
curl -sS -o /dev/null -w '%{http_code}\n' -X POST \
  "https://k5-l3b-day14-hoanloc-2a202603743.onrender.com/ask" \
  -H "X-API-Key: YOUR_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"question": "Hello"}'
# Expected: 200
```

## Environment Variables Set (trên Render Dashboard — không commit giá trị thật)
- `PORT` (Render tự cấp)
- `REDIS_URL` (trỏ tới Render Key Value / Redis Internal URL)
- `AGENT_API_KEY` (đặt trực tiếp trên Render Dashboard)
- `ENVIRONMENT` (`production`)
- `RATE_LIMIT_PER_MINUTE` (`10`)
- `DAILY_BUDGET_USD` (`10.0`)

## Screenshots
- [Deployment dashboard](screenshots/dashboard.png)
- [Service running](screenshots/running.png)
- [Test results](screenshots/test.png)
