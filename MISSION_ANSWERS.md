# Day 14 Lab — Mission Answers

> **Học viên:** Hồ An Lộc (`2A202603743`) — Lớp `K5-L3B`

---

## Part 1: Localhost vs Production

### Exercise 1.1: Anti-patterns phát hiện trong `01-localhost-vs-production/develop/app.py`

Phát hiện **8 anti-pattern** (vượt mức tối thiểu 5):

1. **Hardcode secrets trong mã nguồn (dòng 17–18):** `OPENAI_API_KEY = "sk-hardcoded-fake-key-never-do-this"` và `DATABASE_URL = "postgresql://admin:password123@localhost:5432/mydb"`. Nếu push lên GitHub (đặc biệt repo public), key/mật khẩu bị lộ ngay lập tức và bị kẻ xấu khai thác.
2. **Hardcode cấu hình, không quản lý theo môi trường (dòng 21–22):** `DEBUG = True`, `MAX_TOKENS = 500` viết cứng, không thể đổi giữa dev/staging/production mà không sửa code.
3. **Dùng `print()` thay cho structured logging (dòng 33–38):** Khó lọc theo mức độ (`INFO`/`ERROR`), không có timestamp, không parse tự động được trong log aggregator (Loki, Datadog, CloudWatch).
4. **Log lộ secret ra stdout (dòng 34):** `print(f"[DEBUG] Using key: {OPENAI_API_KEY}")` — làm rò rỉ API key thẳng vào hệ thống log.
5. **Không có Health Check & Readiness Check (dòng 42–43):** Thiếu `/health` và `/ready`, nên cloud platform / load balancer không biết khi nào container bị treo để tự restart hoặc ngừng đẩy traffic vào.
6. **Bind cứng `host="localhost"` (dòng 51):** Chỉ lắng nghe loopback bên trong máy/container, không nhận được request từ bên ngoài khi đóng gói Docker hoặc deploy cloud (phải dùng `0.0.0.0`).
7. **Hardcode `port=8000` và bật `reload=True` (dòng 52–53):** Cloud platform (Railway, Render, Cloud Run) cấp port động qua biến môi trường `PORT`; bật `reload=True` trong production gây tốn tài nguyên và mất ổn định.
8. **Không có Graceful Shutdown & thiếu input validation/error handling:** Khi container nhận `SIGTERM`, process bị ngắt đột ngột làm cắt ngang request đang chạy; endpoint `/ask` nhận `question` qua query string thay vì JSON body có validate.

### Exercise 1.2: Kết quả chạy bản `develop`

Lệnh gọi (bản `develop` nhận `question` qua query parameter):
```bash
curl -s -i -X POST "http://127.0.0.1:8000/ask?question=Hello"
```

Kết quả thực tế:
```http
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 07:43:34 GMT
server: uvicorn
content-length: 95
content-type: application/json

{"answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé."}
```

Kết quả chạy thử bản `production` (truyền động `PORT=8001`):
```http
GET /health → 200 OK
{"status":"ok","uptime_seconds":2.8,"version":"1.0.0","environment":"development","timestamp":"2026-11-26T07:44:15.527560+00:00"}

GET /ready → 200 OK
{"ready":true}

POST /ask (JSON {"question": "Hello"}) → 200 OK
{"question":"Hello","answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic.","model":"gpt-4o-mini"}
```

### Exercise 1.3: Bảng so sánh `develop` vs `production`

| Feature | Develop (`develop/app.py`) | Production (`production/app.py` + `config.py`) | Tại sao quan trọng? |
|---|---|---|---|
| **Config & Secrets** | Hardcode `OPENAI_API_KEY`, `DATABASE_URL`, `DEBUG=True` trong code (dòng 17–22) | Đọc toàn bộ từ biến môi trường qua `Settings` (`config.py`, dòng 15–50), có `validate()` fail-fast nếu thiếu `AGENT_API_KEY` ở `production` | Tuân thủ **12-Factor App**: tách cấu hình khỏi code, tránh lộ secret lên Git, đổi môi trường không cần sửa code |
| **Network binding & Port** | `host="localhost"`, `port=8000`, `reload=True` (dòng 51–53) | `host=settings.host` (`0.0.0.0`), `port=settings.port` (đọc `PORT`), `reload=settings.debug` (dòng 194–198) | Container và cloud cần bind `0.0.0.0` để nhận traffic ngoài và nghe đúng port nền tảng cấp |
| **Health & Readiness** | Không có | Có `GET /health` (liveness, dòng 135–149) và `GET /ready` (readiness trả 503 nếu chưa sẵn sàng, dòng 152–161) | Platform dựa vào `/health` để restart container treo, dựa vào `/ready` để chỉ route traffic khi app sẵn sàng |
| **Logging** | `print()` plain text, còn in cả `OPENAI_API_KEY` (dòng 33–38) | `logging` xuất chuỗi **JSON có cấu trúc** (dòng 28–32, 111–122), chỉ log `question_length` & `client_ip`, không log secret | Log JSON dễ tìm kiếm, lọc và vẽ biểu đồ tự động trên hệ thống tập trung mà không lộ dữ liệu nhạy cảm |
| **Shutdown** | Tắt đột ngột, cắt ngang request đang xử lý | Dùng `lifespan` (dòng 39–68) đặt `is_ready = False` + bắt `SIGTERM` (dòng 180–189) | Cho phép hoàn thành request đang chạy và đóng kết nối sạch sẽ trước khi container dừng (zero-downtime deploy) |
| **CORS & Input** | Không cấu hình CORS, nhận `question` qua query param | Cấu hình `CORSMiddleware` theo `ALLOWED_ORIGINS` (dòng 77–82), nhận JSON body và trả `422` nếu thiếu `question` (dòng 102–108) | Kiểm soát nguồn gọi hợp lệ từ frontend và chuẩn hóa giao tiếp API |

---

## Part 2: Docker

### Exercise 2.1: Trả lời 4 câu hỏi về `02-docker/develop/Dockerfile`

1. **Base image là gì?** `python:3.11` (bản đầy đủ Debian + Python 3.11 + nhiều thư viện/công cụ hệ thống, nặng ~1 GB).
2. **Working directory là gì?** `/app` (`WORKDIR /app`) — mọi lệnh `COPY`, `RUN`, `CMD` sau đó đều chạy tương đối từ thư mục này.
3. **Tại sao `COPY requirements.txt` đứng trước `COPY app.py`?** Để tận dụng **Docker layer cache**: nếu chỉ sửa code (`app.py`) mà không đổi `requirements.txt`, Docker tái sử dụng layer đã `pip install` trước đó thay vì cài lại toàn bộ thư viện, giúp rebuild nhanh hơn rất nhiều.
4. **`CMD` vs `ENTRYPOINT` khác nhau thế nào?**
   - `CMD` đặt lệnh mặc định nhưng **dễ bị ghi đè** khi truyền tham số vào `docker run <image> <lệnh-mới>`.
   - `ENTRYPOINT` cố định chương trình thực thi chính của container; tham số truyền thêm ở `docker run` sẽ được nối làm đối số cho `ENTRYPOINT` (chỉ bị ghi đè khi dùng cờ `--entrypoint`).

### Exercise 2.2: Build và chạy `my-agent:develop`

Build từ gốc repo (`docker build -f 02-docker/develop/Dockerfile -t my-agent:develop .`), chạy container map cổng `8000:8000` và test:

```bash
curl -s -i -X POST "http://localhost:8000/ask?question=What+is+Docker"
```

Kết quả thực tế:
```http
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 08:09:03 GMT
server: uvicorn
content-length: 103
content-type: application/json

{"answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!"}
```

### Exercise 2.3: So sánh Multi-stage build (`develop` vs `advanced`)

- **Stage 1 (`builder`):** Dùng `python:3.11-slim`, cài công cụ biên dịch (`gcc`, `libpq-dev`) và chạy `pip install --no-cache-dir --user -r requirements.txt` vào `/root/.local`. Image này không dùng để deploy.
- **Stage 2 (`runtime`):** Bắt đầu mới từ `python:3.11-slim`, tạo non-root user `appuser`, chỉ `COPY --from=builder /root/.local` (các package đã cài) cùng source code, thiết lập `USER appuser` và `HEALTHCHECK`. Nhờ loại bỏ hoàn toàn `gcc`, `libpq-dev`, cache apt và dùng base `slim` thay vì full `python:3.11`, image nhỏ gọn và an toàn hơn hẳn.

**Kích thước đo thực tế bằng `docker images my-agent`:**
- `my-agent:develop`: **1.15 GB** (~1,150 MB)
- `my-agent:advanced`: **163 MB**
- **Chênh lệch:** Giảm **~987 MB** (**85.8%**)

### Exercise 2.4: Docker Compose stack (`02-docker/production/`)

**Sơ đồ kiến trúc:**
```text
Client ──(HTTP :80)──▶ Nginx (Reverse Proxy, Rate Limit, Security Headers)
                           │ (mạng nội bộ: internal)
                           ▼
                      Agent (:8000, FastAPI + uvicorn 2 workers)
                       ├──▶ Redis (:6379, redis:7-alpine, cache & rate limit)
                       └──▶ Qdrant (:6333, qdrant:v1.9.0, vector DB cho RAG)
```

- Các service giao tiếp với nhau qua DNS nội bộ của Docker network `internal` (`agent:8000`, `redis:6379`, `qdrant:6333`). Chỉ `nginx` mở cổng `80`/`443` ra ngoài.
- `agent` đợi `redis` và `qdrant` đạt trạng thái `healthy` (`depends_on: condition: service_healthy`) rồi mới khởi động.

**Kết quả test qua Nginx (`http://localhost`):**
```http
GET /health → HTTP/1.1 200 OK (Server: nginx)
X-Frame-Options: DENY
X-Content-Type-Options: nosniff
X-XSS-Protection: 1; mode=block
{"status":"ok","uptime_seconds":130.6,"version":"2.0.0","timestamp":"2026-11-26T08:15:04.363418"}

POST /ask ({"question": "Explain microservices"}) → HTTP/1.1 200 OK (Server: nginx)
{"answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."}
```

---

## Part 3: Cloud Deployment

### Exercise 3.1 / 3.2: Deploy Agent Part 6 (`06-lab-complete/`) lên Cloud

- **Nền tảng chính:** Render (Web Service Docker + Render Key Value / Redis, region Singapore)
- **Public URL:** https://k5-l3b-day14-hoanloc-2a202603743.onrender.com
- **Screenshots:** `screenshots/dashboard.png`, `screenshots/running.png`, `screenshots/test.png` (chi tiết xem [DEPLOYMENT.md](DEPLOYMENT.md))

### So sánh `railway.toml` vs `render.yaml` (Exercise 3.2)

| Tiêu chí | `railway.toml` (Railway) | `render.yaml` (Render Blueprint) | Vì sao khác nhau? |
|---|---|---|---|
| **Định dạng & phạm vi** | TOML, chỉ cấu hình **build & deploy của 1 service** (`[build]`, `[deploy]`) | YAML (Infrastructure as Code), khai báo được **cả stack nhiều service** (`web`, `redis`, `database`, `disk`) | Render hướng tới IaC toàn bộ hạ tầng qua Blueprint trong 1 file; Railway quản lý các service phụ (Redis/DB) trực quan trên canvas/CLI |
| **Cách khai báo env & secrets** | Không khai báo trong file; đặt qua Railway Dashboard hoặc `railway variables set` | Khai báo trực tiếp danh sách `envVars` với `value`, `sync: false` (nhập tay) hoặc `generateValue: true` (tự sinh secret) | Giúp đồng bộ schema biến môi trường qua Git mà vẫn không lộ giá trị secret |
| **Chọn region & plan** | Không khai báo trong `railway.toml` (chỉnh trên dashboard) | Khai báo trực tiếp `region: singapore`, `plan: free`, `autoDeploy: true` | Blueprint của Render cho phép tái tạo giống hệt môi trường chỉ bằng 1 click từ GitHub |
| **Health check & restart** | `healthcheckPath = "/health"`, `healthcheckTimeout`, `restartPolicyType`, `restartPolicyMaxRetries` | `healthCheckPath: /health` | Railway cho tinh chỉnh sâu hơn policy restart/timeout ngay trong file config |

### Exercise 3.3: Mô tả CI/CD Pipeline trên GCP Cloud Run (`cloudbuild.yaml` & `service.yaml`)

Pipeline tự động chạy trên **Google Cloud Build** khi push lên nhánh `main` đi qua 4 bước tuần tự (`waitFor`):
1. **Test (`test`):** Dùng image `python:3.11-slim`, cài `requirements.txt` và chạy `pytest tests/` để đảm bảo code qua kiểm thử trước khi build.
2. **Build (`build`):** Dùng `gcr.io/cloud-builders/docker` build image gắn 2 tag (`$COMMIT_SHA` và `latest`), tận dụng `--cache-from` từ bản `latest` để tăng tốc.
3. **Push (`push`):** Đẩy toàn bộ tag image lên Container Registry (`gcr.io/$PROJECT_ID/ai-agent`).
4. **Deploy (`deploy`):** Gọi `gcloud run deploy` triển khai image `$COMMIT_SHA` lên Cloud Run (`asia-southeast1`), kết hợp cấu hình trong `service.yaml`: autoscale `minScale=1` (tránh cold start) đến `maxScale=10`, `containerConcurrency=80`, giới hạn `1 CPU / 512Mi RAM`, lấy secrets an toàn từ **Secret Manager** (`secretKeyRef`), và gắn `livenessProbe` (`/health`) + `startupProbe` (`/ready`).

---

## Part 4: API Security

### Exercise 4.1: API Key Authentication (`04-api-gateway/develop/app.py`)

- **API key được kiểm tra ở đâu?** Trong dependency `verify_api_key()` (dòng 39–54), đọc header `X-API-Key` qua `APIKeyHeader(name="X-API-Key", auto_error=False)` và inject vào endpoint `/ask` bằng `Depends(verify_api_key)`.
- **Nếu thiếu hoặc sai key:** Thiếu key → trả `401 Unauthorized`; sai key → trả `403 Forbidden` (ở Part 6 chuẩn hóa thiếu/sai đều trả `401`).
- **Cách rotate key:** Vì key đọc từ biến môi trường `AGENT_API_KEY`, chỉ cần cập nhật biến môi trường trên nền tảng và restart/redeploy service (hoặc hỗ trợ đồng thời 2 key cũ/mới trong giai đoạn chuyển tiếp để không gây downtime).

**Output thực tế (`AGENT_API_KEY=secret-key-123`):**
```http
# 1. Không có key → 401
HTTP/1.1 401 Unauthorized
content-type: application/json

{"detail":"Missing API key. Include header: X-API-Key: <your-key>"}

# 2. Có header X-API-Key: secret-key-123 → 200
HTTP/1.1 200 OK
content-type: application/json

{"question":"Hello","answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic."}
```

### Exercise 4.2 & 4.3: JWT Authentication & Rate Limiting (`04-api-gateway/production/`)

- **JWT flow (`auth.py`):** Client gửi `username`/`password` (`student`/`demo123`) tới `POST /auth/token` → server xác thực và ký JWT (thuật toán `HS256`, chứa `sub`, `role`, `iat`, `exp` hết hạn sau 60 phút). Khi gọi `POST /ask`, client gửi `Authorization: Bearer <TOKEN>`, server giải mã và xác minh chữ ký stateless (không cần query DB mỗi request).
- **Thuật toán Rate Limiting (`rate_limiter.py`):** **Sliding Window Counter** (dùng `deque` lưu timestamp các request trong 60 giây gần nhất; mỗi request mới loại bỏ timestamp cũ hơn `now - 60`).
- **Giới hạn & phân quyền theo role:**
  - Role `user` (`student`): **10 requests/phút** (`rate_limiter_user`).
  - Role `admin` (`teacher`): **100 requests/phút** (`rate_limiter_admin`) — hoặc có thể bỏ qua bước kiểm tra limiter nếu `role == "admin"`.

**Output thực tế (`student` / `demo123`, token đã che):**
```http
# Lấy token tại POST /auth/token → 200 OK
Token: eyJhbGciOiJIUzI...<MASKED>

# Request 1 với Authorization: Bearer eyJhbGciOiJIUzI...<MASKED> → 200 OK
HTTP/1.1 200 OK
x-content-type-options: nosniff
x-frame-options: DENY
x-xss-protection: 1; mode=block
referrer-policy: strict-origin-when-cross-origin

{"question":"Explain JWT","answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận.","usage":{"requests_remaining":9,"budget_remaining_usd":1.9e-05}}

# Vòng lặp gửi liên tiếp 11 request:
Req 1..10 -> HTTP/1.1 200 OK
Req 11    -> HTTP/1.1 429 Too Many Requests

# Chi tiết response 429:
HTTP/1.1 429 Too Many Requests
x-ratelimit-limit: 10
x-ratelimit-remaining: 0
x-ratelimit-reset: 1795681056
retry-after: 59
content-type: application/json

{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
```

### Exercise 4.4: Cost Guard (`cost_guard.py`)

- **Cách hoạt động:**
  1. **Trước khi gọi LLM (`check_budget`):** Đọc tổng chi phí đã dùng (theo ngày hoặc tháng) của user và toàn hệ thống. Nếu vượt ngưỡng (`daily_budget_usd` / `monthly_budget_usd`) → chặn ngay bằng **`HTTP 402 Payment Required`** (không gọi LLM, không tốn tiền).
  2. **Sau khi gọi LLM (`record_usage` / `record_cost`):** Tính chi phí theo số input/output tokens (`PRICE_PER_1K_INPUT_TOKENS`, `PRICE_PER_1K_OUTPUT_TOKENS`) và cộng dồn vào bộ đếm.
  3. **Triển khai với Redis trên production:** Dùng key theo chu kỳ (vd `budget:{user_id}:{YYYY-MM}` hoặc `cost:daily:{YYYY-MM-DD}`), đọc bằng `GET`, cộng dồn atomic bằng `INCRBYFLOAT` và đặt `EXPIRE` (vd 32 ngày cho budget tháng, 2 ngày cho budget ngày) để tự reset và chia sẻ state giữa nhiều worker/instance.
- **Vì sao cần CẢ Rate Limiting lẫn Cost Guard?**
  - **Rate Limiting** bảo vệ **tốc độ & hạ tầng** (chống spam/DDoS, giới hạn số request/phút).
  - **Cost Guard** bảo vệ **tiền/ngân sách** (một user gửi đều đặn dưới mức rate limit nhưng mỗi prompt cực dài vẫn có thể đốt sạch tiền API nếu không có trần chi phí).

---

## Part 5: Scaling & Reliability

### Exercise 5.1: Health Check (`/health`) vs Readiness Check (`/ready`)

- **`GET /health` (Liveness Probe):** Trả lời câu hỏi *"Process còn sống không?"*. Luôn trả `200 OK` miễn là server còn phản hồi (kể cả khi Redis tạm mất kết nối). Nếu `/health` fail hoặc timeout, platform (Docker/K8s/Railway/Render) sẽ **restart container**.
- **`GET /ready` (Readiness Probe):** Trả lời câu hỏi *"Instance này đã sẵn sàng nhận traffic chưa?"*. Kiểm tra các dependency thiết yếu (như `redis.ping()`) và cờ `_is_ready`. Khi đang khởi động, đang shutdown hoặc mất kết nối Redis → trả **`503 Service Unavailable`** để Load Balancer tạm ngưng đẩy traffic vào instance đó mà không cần restart oan.

### Exercise 5.2: Graceful Shutdown (`SIGTERM`)

- Khi platform/orchestrator muốn dừng hoặc rolling-deploy container, nó gửi tín hiệu **`SIGTERM`** (khác với `SIGKILL` giết ngay lập tức).
- Quy trình xử lý chuẩn trong `05-scaling-reliability/develop/app.py`:
  1. Đặt `_is_ready = False` để `/ready` trả `503` → Load Balancer ngừng gửi request mới.
  2. Đợi toàn bộ request đang xử lý (`_in_flight_requests > 0`) hoàn tất trong khoảng `timeout_graceful_shutdown=30` giây.
  3. Đóng kết nối sạch sẽ trong `lifespan` shutdown và thoát với **exit code 0**.
  4. Lưu ý quan trọng với `uvicorn`: nếu tự đăng ký handler `signal.signal(signal.SIGTERM, ...)`, phải gọi lại handler cũ của uvicorn (hoặc để uvicorn tự xử lý qua `lifespan`), nếu không process sẽ bị treo và bị `SIGKILL` sau 10 giây.

### Exercise 5.3 – 5.5: Stateless Design & Load Balancing (`05-scaling-reliability/production/`)

- **Vì sao state trong RAM bị hỏng khi scale nhiều instance?** Mỗi container có vùng nhớ RAM riêng biệt. Nếu lưu `conversation_history` trong dict Python trên RAM, request 1 đi vào `agent-1` nhưng request 2 được Nginx đẩy sang `agent-2` sẽ không thấy lịch sử chat cũ.
- **Giải pháp Stateless:** Đẩy toàn bộ session/history sang **Redis** dùng chung (`session:{session_id}` với TTL 3600s). Mọi instance đều đọc/ghi cùng một nguồn dữ liệu.

**Kết quả chạy thực tế `docker compose -p k5-day14-scaling up -d --build --scale agent=3` + `python test_stateless.py` (cổng `8080`, endpoint `POST /chat`):**
```text
Session ID: a601a7de-187a-44a3-9f50-be9bf74bbdb6

Request 1: [instance-258d98]  Q: What is Docker?
Request 2: [instance-5c954b]  Q: Why do we need containers?
Request 3: [instance-63d579]  Q: What is Kubernetes?
Request 4: [instance-258d98]  Q: How does load balancing work?
Request 5: [instance-5c954b]  Q: What is Redis used for?

Total requests: 5
Instances used: {'instance-258d98', 'instance-63d579', 'instance-5c954b'}
✅ All requests served despite different instances!

--- Conversation History ---
Total messages: 10 (5 user + 5 assistant)
✅ Session history preserved across all instances via Redis!
```

- **Giải thích kết quả:** Nginx đã phân tán 5 request theo cơ chế round-robin đều qua cả 3 container (`instance-258d98`, `instance-5c954b`, `instance-63d579`). Dù mỗi lượt chat được xử lý bởi một instance khác nhau, endpoint `GET /chat/{session_id}/history` vẫn đọc đủ **10/10 tin nhắn** vì toàn bộ lịch sử được lưu tập trung trong Redis.

---

## Part 6: Final Project — Kết quả `check_production_ready.py`

Chạy đầy đủ trong `06-lab-complete/` trên môi trường Linux POSIX (WSL2 Ubuntu + Docker 25.0.3):
- Build image multi-stage (`python:3.11-slim`, user non-root `appuser`): **201 MB** (< 500 MB), build 37s
- Graceful shutdown `SIGTERM`: request đang chạy trả `200`, thoát `exit code 0`
- `docker stop`: thoát êm `exit code 0` trong **0.7s** (< 10s)

```text
================================================================
  📋 Checklist Deliverable
     ✅ Dockerfile (multi-stage, < 500 MB)
     ✅ docker-compose.yml (agent + redis)
     ✅ .dockerignore
     ✅ Health check endpoint (GET /health)
     ✅ Readiness endpoint (GET /ready)
     ✅ API Key authentication
     ✅ Rate limiting
     ✅ Cost guard
     ✅ Config từ environment variables
     ✅ Structured logging
     ✅ Graceful shutdown
     ✅ Public URL ready (Railway / Render config)
----------------------------------------------------------------
  Result: 12/12 tiêu chí đạt · 43/43 checks passed
  🎉 PASS 12/12 — PRODUCTION READY! Deploy nào!
================================================================
```

---

## AI Log

| Phần | Đã hỏi / nhờ AI gì | Kết quả nhận được | Tự kiểm tra & xác minh |
|---|---|---|---|
| Setup & Plan | Lên kế hoạch tổng thể toàn bộ bài lab Day 14 theo chuẩn lớp K5 trên Windows | Lộ trình 9 mốc CP0–CP8, lưu ý đặc thù K5 & WSL2 | Đọc đối chiếu trực tiếp với `README.md`, `CHECKPOINTS.md`, `RUBRIC.md` |
| Part 1 | Phân tích anti-pattern trong `develop/app.py` và đối chiếu với `production/app.py` | 8 anti-pattern kèm số dòng code và bảng so sánh 12-Factor | Tự cài `.venv`, chạy thật cả 2 server (`develop` cổng 8000, `production` cổng 8001) và kiểm chứng bằng `curl` |
| Part 2 | Giải thích Dockerfile, multi-stage build, kiến trúc Docker Compose & lệnh chạy chuẩn K5 | Câu trả lời Exercise 2.1, sơ đồ stack 2.4 và hướng dẫn lệnh `-p k5-day14-docker` | Tự build 2 image (`1.15GB` vs `163MB`), chạy stack 4 containers, test `/health` và `/ask` qua Nginx |
| Part 4 | Giải thích cơ chế API Key, JWT, Sliding Window Rate Limit & Cost Guard | Tóm tắt kiến trúc 3 lớp bảo vệ và kịch bản test `401 / 200 / 429` | Chạy thật cả `develop` và `production`, tự bắn loop 11 requests thấy `200 → 429` với header `Retry-After` |
| Part 5 | Giải thích `/health` vs `/ready`, `SIGTERM`, Stateless Redis & lệnh scale 3 instance | Tóm tắt khái niệm và lệnh `-p k5-day14-scaling --scale agent=3` | Tự chạy stack 3 agent + Redis + Nginx, chạy `test_stateless.py` thấy đủ 3 instance và bảo toàn 10/10 messages |
| Part 6 | Gợi ý cài đặt 12 tiêu chí production trong `06-lab-complete/` (config, auth, Redis rate limit, cost guard, JSON log, multi-stage Dockerfile, compose, railway/render config) | Hoàn thiện mã nguồn các module `app/*.py` và cấu hình container/deploy | Tự rà soát từng file và chạy kiểm chứng đầy đủ `check_production_ready.py` trên WSL2 Ubuntu + Docker đạt **PASS 12/12 (43/43 checks)** |
| Part 3 (CP6) | Hướng dẫn deploy Render (Web Service Docker + Key Value Redis), viết `DEPLOYMENT.md`, so sánh `railway.toml` vs `render.yaml` và tóm tắt Cloud Run | URL public trên Render + bảng so sánh + mô tả 4 bước pipeline `cloudbuild.yaml` | Tự tạo Redis + Web Service trên Render, chạy 4 lệnh curl tự kiểm đạt `200 / 200 / 401 / 200` |
| Part 7 (CP7) | Thêm metric `agent_question_length_chars`, bổ sung 2 entry `KNOWLEDGE_BASE` và viết `.github/workflows/eval.yml` | Chạy đủ 7 bài load test + 3 bài eval và tổng hợp bảng số liệu mục 1–3 trong `BENCHMARK_REPORT.md` | Đối chiếu từng con số với 10 file JSON thật trong `reports/`, `eval_v2_fixed.json` đạt **23/23 (100%), 0 regression** |
| Part 7 (CP8) | Debug lỗi thiếu `PYTHONUSERBASE` trong `production/Dockerfile`, thêm `--no-deps` cho Locust headless và tổng hợp Mục 4–5 `BENCHMARK_REPORT.md` | Sửa `production/Dockerfile`, trích xuất trace chậm `45a9a1d7acba87a499704c48d6e5383e`, đối chiếu `scale_1/3_stats.csv` và kiểm tra 7 ảnh | Tự chạy stack `k5-day14-observability`, chạy `promtool test rules` (`SUCCESS`), kích hoạt 2 alert `FIRING` và chụp đủ 7 ảnh nộp bài |
