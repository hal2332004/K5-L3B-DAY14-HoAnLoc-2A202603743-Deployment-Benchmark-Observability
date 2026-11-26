# Benchmark & Observability Report — Day 14

> Mọi con số dưới đây được lấy trực tiếp từ các file report JSON trong `reports/`, file CSV trong `benchmark-results/` và ảnh chụp trong `screenshots/`.

**Họ tên:** Hồ An Lộc (`2A202603743`) — Lớp `K5-L3B`  
**Ngày chạy:** 2026-11-26  
**Môi trường:** Windows 11 + Python 3.12 (`.venv`) + Docker Desktop 25.0.3 (WSL2 Ubuntu backend)

---

## 1. SLO của agent

| SLI | SLO | Lý do chọn ngưỡng này |
|---|---|---|
| p95 latency `/ask` | < 500 ms | 95% người dùng nhận phản hồi dưới nửa giây (mock LLM trung bình ~180–220ms), tránh cảm giác lag khi chat |
| Error rate `/ask` | < 2.0 % | Chấp nhận tối đa ~1% lỗi ngẫu nhiên từ upstream LLM (retry/fallback xử lý phần còn lại), giữ độ tin cậy ≥ 98% |
| Accuracy trên golden dataset | ≥ 85 % (mục tiêu 100% sau sửa KB) | Đảm bảo agent v2 trả lời đúng phần lớn câu hỏi kiến thức lõi và không gây regression trước khi merge/deploy |

---

## 2. Benchmark hiệu năng (develop, `load_test.py`)

### 2.1 Concurrency vs latency (agent v2, 300 requests/mức, `MOCK_SLOW_RATE=0.03`, `MOCK_ERROR_RATE=0.01`)

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
|---|---|---|---|---|---|---|
| 1 (`load_v2_c1.json`) | 3.43 | 203.5 | 1678.7 | 1732.4 | 0.67% (2/300) | FAIL |
| 10 (`load_v2_c10.json`) | 38.43 | 190.4 | 231.1 | 1665.6 | 1.00% (3/300) | PASS |
| 50 (`load_v2_c50.json`) | 105.72 | 206.2 | 590.3 | 1693.5 | 1.33% (4/300) | FAIL |
| 100 (`load_v2_c100.json`) | 42.00 | 1107.2 | 5186.7 | 5352.1 | 1.00% (3/300) | FAIL |

**Nhận xét:** RPS **không** tăng tuyến tính theo concurrency. Từ `c=1 → 10 → 50`, RPS tăng mạnh (`3.43 → 38.43 → 105.72 req/s`) nhờ xử lý bất đồng bộ (async I/O). Tuy nhiên đến `c=100`, một process `uvicorn` đơn lẻ bắt đầu bão hòa (saturation) ở tầng event loop/socket trên Windows: hàng đợi request bị ùn ứ làm **p50 vọt lên 1107.2 ms**, **p95 lên 5186.7 ms**, và **RPS thậm chí tụt từ 105.72 xuống còn 42.00 req/s**. Ngoài ra, ở `c=1`, mẫu 300 request có tỷ lệ request chậm ngẫu nhiên hơi vượt 5% nên `p95` rơi đúng vào nhóm tail latency (`1678.7 ms`).

### 2.2 Tail latency (agent v2, 300 requests, `concurrency=20`)

| `MOCK_SLOW_RATE` | avg (ms) | p95 (ms) | p99 (ms) |
|---|---|---|---|
| 0 (`load_v2_slow_0.json`) | 194.7 | 235.2 | 249.5 |
| 0.03 (mặc định, `load_v2_slow_0.03.json`) | 236.2 | 238.5 | 1699.4 |
| 0.1 (`load_v2_slow_0.1.json`) | 345.5 | 1697.8 | 1729.3 |

**Nhận xét:** **`p99` và `p95`** nhạy nhất với request chậm:
- Khi `MOCK_SLOW_RATE` tăng từ `0 → 0.03`, `avg` chỉ tăng nhẹ **+41.5 ms** (`194.7 → 236.2 ms`), nhìn rất "ổn", nhưng `p99` nhảy vọt **+1449.9 ms** (`249.5 → 1699.4 ms`).
- Khi `MOCK_SLOW_RATE = 0.1` (> 5% số request bị chậm), `avg` mới chỉ là `345.5 ms` (< 500 ms), nhưng **cả `p95` (`1697.8 ms`) lẫn `p99` (`1729.3 ms`) đều vỡ SLO nặng**.
- **Kết luận:** Average (trung bình) bị làm mượt bởi 90–97% request nhanh nên **che giấu hoàn toàn nhóm người dùng bị chờ lâu (tail latency)**. Vì vậy SLO luôn phải đặt theo percentile (`p95`/`p99`).

---

## 3. Benchmark chất lượng (develop, `eval/run_eval.py`, 23 câu `golden_dataset.jsonl`)

| Chỉ số | Agent v1 (`eval_v1.json`) | Agent v2 (`eval_v2.json`) | Agent v2 sau sửa KB (`eval_v2_fixed.json`) |
|---|---|---|---|
| Accuracy | 4.35% (1/23) | 91.30% (21/23) | 100.00% (23/23) |
| Avg tokens / câu | 56.4 | 109.0 | 114.0 |
| Tổng cost (USD) | $0.000395 | $0.000759 | $0.000793 |
| Cost / câu đúng (USD) | $0.00039495 | $0.00003616 | $0.00003449 |
| Quality gate | FAIL | PASS (≥ 80%, 0 regression) | PASS (≥ 100%, 0 regression) |

**Những câu v2 trả lời sai ban đầu và cách bạn sửa:**

| ID | Keyword bị thiếu | Bạn đã sửa gì |
|---|---|---|
| `security-02` | `token`, `hết hạn`, `chữ ký` | Thêm tài liệu giải thích sự khác nhau giữa API key và JWT (token có chữ ký số, thời điểm hết hạn, xác minh stateless) vào `KNOWLEDGE_BASE` trong `develop/utils/mock_llm.py` (và đồng bộ sang `production/utils/mock_llm.py`) |
| `scaling-03` | `cpu`, `memory`, `custom metrics` | Thêm tài liệu giải thích Kubernetes HPA (Horizontal Pod Autoscaler scale pod theo CPU, memory hoặc custom metrics như RPS/hàng đợi) vào `KNOWLEDGE_BASE` |

**Quality Gate trong CI (`.github/workflows/eval.yml`):**
- File [.github/workflows/eval.yml](.github/workflows/eval.yml) chạy tự động trên mỗi `pull_request`: bật agent v2 (`MOCK_ERROR_RATE=0`) và gọi `python eval/run_eval.py --url http://localhost:8000 --min-accuracy 0.85`.
- Nếu accuracy dưới ngưỡng hoặc có câu bị **regression** so với baseline, `run_eval.py` thoát với **exit code 1** → GitHub Actions đánh dấu job **FAIL** và chặn merge PR vào `main`.

**Nhận xét về trade-off chất lượng / chi phí / latency giữa v1 và v2:**
- Agent **v2** (có bước retrieval RAG) tốn gần gấp đôi số token mỗi câu (`109.0 → 114.0` so với `56.4` của v1) và thêm ~20ms latency cho bước tìm tài liệu, làm tổng cost tăng ~2x (`$0.000793` vs `$0.000395`).
- Tuy nhiên, accuracy nhảy từ **4.35% lên 91.3% (và 100% sau khi bổ sung KB)**, kéo **chi phí trên mỗi câu trả lời đúng (cost/câu đúng) giảm hơn 11 lần** (từ `$0.00039495` xuống `$0.00003449`). Do đó đánh đổi thêm token và ~20ms retrieval là hoàn toàn xứng đáng.

---

## 4. Observability stack (production)

### 4.1 Screenshot & Quan sát Exercise 7.4

- [x] Dashboard Grafana khi đang có tải (`screenshots/grafana-dashboard.png`)
- [x] Một trace chậm trong Jaeger (`screenshots/jaeger-slow-trace.png`)
- [x] Một trace lỗi trong Jaeger (`screenshots/jaeger-error-trace.png`)
- [x] Trang Alerts của Prometheus với ≥ 2 alert đang **firing** (`screenshots/prometheus-alert-firing.png`)

**Trả lời Exercise 7.4:**
1. **Khoảng cách giữa `avg` và `p95`/`p99`:** Trên tải bình thường (`MOCK_SLOW_RATE=0.03`), `avg` chỉ quanh ~220–240ms nhưng `p99` nhảy lên ~1700ms — khoảng cách lớn này cho thấy tồn tại **tail latency** từ upstream LLM (3% request chậm bất thường).
2. **Nginx chia đều traffic:** Trên panel *Requests/s theo instance*, các instance `agent` nhận lượng RPS gần như bằng nhau nhờ cơ chế round-robin + Docker DNS discovery trong `nginx.conf`.
3. **Vì sao `input tokens/s` lớn hơn `output tokens/s`?** Vì agent v2 (RAG) ghép cả `SYSTEM_PROMPT` + đoạn tài liệu `context` tìm được từ knowledge base + câu hỏi người dùng vào prompt đầu vào, nên prompt input dài hơn đáng kể so với câu trả lời ngắn gọn ở output.
4. **`curl -i http://localhost:8080/metrics` trả về gì và vì sao?** Trả về **`HTTP/1.1 404 Not Found`** (từ Nginx `Server: nginx/1.28.3`). Nginx cố tình chặn `/metrics` từ bên ngoài để không lộ thông tin vận hành/chi phí nội bộ; chỉ Prometheus nằm cùng mạng nội bộ `obs_net` mới scrape trực tiếp `agent:8000/metrics`.

### 4.2 Thí nghiệm "phá hệ thống" (`promtool test rules` → `SUCCESS`)

| # | Thay đổi | Alert nào firing | Thời gian từ lúc đổi → firing | Panel nào phản ánh rõ nhất |
|---|---|---|---|---|
| A | `MOCK_ERROR_RATE=0.2` | `AgentHighErrorRate` (`for: 1m`, `FIRING`) | ~1 phút 15 giây (15s scrape/eval + `for: 1m`) | Error rate (%) & LLM calls error |
| B | `MOCK_SLOW_RATE=0.3` | *(không chạy — chọn A & C theo yêu cầu ≥ 2 alert)* | — | p95/p99 latency |
| C | `LLM_MODEL=mock-llm-large` | `LLMCostBurnRateHigh` (`for: 2m`, `FIRING`, đạt `$22.85/giờ` > `$2/giờ`) | ~2 phút 15 giây (15s scrape/eval + `for: 2m`) | Cost burn rate (USD/giờ) & LLM p95 |
| D | `docker pause` 1 instance | *(không chạy — đã phân tích cơ chế DNS & 504)* | — | Instances up |
| E | `AGENT_VERSION=v1` | Không có | N/A | Retrieval hit ratio tụt về 0, bảng version đổi sang v1 |

**Thí nghiệm E không làm alert nào firing. Bạn sẽ phát hiện loại sự cố này trong production bằng cách nào?**

Observability hạ tầng (metrics/traces/alerts) chỉ đo được sức khỏe kỹ thuật (HTTP 200, latency thấp, không crash), không biết câu trả lời có đúng hay không. Để phát hiện suy giảm chất lượng như thí nghiệm E cần:
1. Chạy **automated eval / quality gate** trên golden dataset trong CI/CD trước khi deploy.
2. Theo dõi **online quality metrics** trên production: retrieval hit ratio, tỷ lệ thumbs-up/down của người dùng, và chạy **LLM-as-a-judge** định kỳ trên mẫu traffic thật.

### 4.3 Debug bằng trace

Chọn 1 trace chậm nhất tìm được trong Jaeger (`http://localhost:16686/trace/45a9a1d7acba87a499704c48d6e5383e`):

- `trace_id`: `45a9a1d7acba87a499704c48d6e5383e`
- Tổng thời gian (`POST /ask`): **1715.34 ms** (`agent.run`: 1712.75 ms)
- Span chiếm nhiều thời gian nhất: **`chat mock-llm-small`** (**1694.17 ms**, chiếm **98.8%** tổng thời gian; trong khi `agent.retrieve_context` chỉ mất **18.35 ms** ~ 1.1% — chứng tỏ nút thắt nằm ở lời gọi LLM upstream chứ không phải bước retrieval hay code FastAPI)
- Dòng log tương ứng (grep theo `trace_id` từ `docker compose -p k5-day14-observability logs agent`):

```json
{"ts": "2026-11-26T10:02:09.061819+00:00", "level": "INFO", "service": "observable-agent", "instance": "de42485a25ec", "event": "llm_call", "trace_id": "45a9a1d7acba87a499704c48d6e5383e", "span_id": "030a3352bd698338", "request_id": "2b417b73e68a", "model": "mock-llm-small", "agent_version": "v2", "input_tokens": 76, "output_tokens": 39, "cost_usd": 3.5e-05, "llm_ms": 1694.5}
```

---

## 5. Benchmark scaling (production, Locust headless, 100 users, 2 phút)

Số liệu lấy trực tiếp từ `benchmark-results/scale_1_stats.csv` và `benchmark-results/scale_3_stats.csv` (dòng `Aggregated` và `POST /ask`):

| Số instance | RPS (Aggregated / `/ask`) | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
|---|---|---|---|---|---|
| 1 (`scale_1_stats.csv`) | 63.38 / 57.66 | 190 / 200 | 370 / 410 | 1700 / 1700 | 59 (0.75% / 0.83%) |
| 3 (`scale_3_stats.csv`) | 63.47 / 57.60 | 190 / 190 | 230 / 230 | 1700 / 1700 | 71 (0.90% / 1.00%) |

**Giải thích kết quả:**
- **Scale lên 3 instance cải thiện rõ rệt `p95`:** Với `/ask`, `p95` giảm mạnh từ **410 ms xuống 230 ms** (`Aggregated`: `370 ms → 230 ms`; riêng `/health` `p95` giảm từ `50 ms → 8 ms`) do giảm hẳn áp lực CPU (`limit: 0.5 CPU/container`) và hàng đợi event loop khi 100 user gọi đồng thời.
- **Vì sao RPS (~63.4 req/s) và `p99` (1700 ms) gần như không đổi?**
  - RPS bị chặn trên bởi tải sinh ra từ phía client (100 user Locust với `wait_time = 0.5–2s`).
  - `p99 = 1700 ms` không giảm khi scale vì nút thắt của tail latency nằm ở **thời gian chờ upstream LLM (`MOCK_SLOW_MS = 1500 ms`)**, không phải ở tài nguyên container agent. Để giảm `p99` phải tối ưu phía LLM (streaming, timeout + hedging/fallback model, semantic caching).

---

## 6. Kết luận

- 3 điều bạn học được về benchmark & observability:
  1. **Tail latency quan trọng hơn average:** Chỉ 3–10% request chậm đã làm `p95`/`p99` vỡ SLO dù latency trung bình trông vẫn bình thường.
  2. **Chất lượng phải đo bằng Eval + Quality Gate:** Chi phí/câu đúng phản ánh hiệu quả thực tế tốt hơn chi phí/câu, và lỗi chất lượng (như nhầm sang v1) sẽ không bao giờ làm đỏ các alert hạ tầng.
  3. **Liên kết 3 trụ cột Metrics – Traces – Logs:** Dashboard (Grafana) báo *có vấn đề gì*, Jaeger trace chỉ ra *chậm/lỗi ở span nào*, và `trace_id` trong log JSON cung cấp *ngữ cảnh chi tiết* để sửa lỗi nhanh.
- Nếu đưa agent này lên production thật, bạn sẽ thêm metric / alert nào nữa?
  - Thêm metric **retrieval hit ratio** (cảnh báo khi tỷ lệ tìm thấy tài liệu tụt bất thường), **TTFT (Time To First Token)** cho streaming, **rate limit / budget rejection rate** (`429`/`402`), và **synthetic health probe từ bên ngoài** để bắt lỗi `504` ở tầng Nginx/Load Balancer.
