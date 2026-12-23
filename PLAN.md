# HireHub — Kế hoạch project portfolio Fullstack

> Mục tiêu: một project hoàn chỉnh bằng **ReactJS + Python/FastAPI + PostgreSQL**, deploy được, có tài khoản demo, test và README tốt để ứng tuyển Fullstack.

## 1. Ý tưởng

HireHub là web tuyển dụng có 2 vai trò:

- **Candidate (ứng viên):** tìm việc, lọc việc, lưu việc, nộp hồ sơ kèm CV, theo dõi trạng thái ứng tuyển.
- **Company (nhà tuyển dụng):** tạo hồ sơ công ty, đăng tin, quản lý tin, xem ứng viên, cập nhật trạng thái hồ sơ.

Điểm mạnh khi phỏng vấn: auth + phân quyền, quan hệ dữ liệu nhiều-nhiều, tìm kiếm/lọc/phân trang, upload file, trạng thái nghiệp vụ, dashboard, test, Docker và deploy.

## 2. Stack chốt

### Frontend
- ReactJS + Vite
- React Router
- TanStack Query (cache, loading/error state cho API)
- Tailwind CSS
- React Hook Form + Zod (form và validation)
- Axios hoặc một fetch wrapper tự viết

### Backend
- Python + FastAPI
- SQLAlchemy 2.x + Alembic (migration)
- Pydantic / pydantic-settings
- PostgreSQL + psycopg
- JWT: access token ngắn hạn (refresh token trong httpOnly cookie: chưa làm, hướng phát triển); rate limiting in-memory cho login/register (Tuần 4, local)
- Hash mật khẩu bằng Argon2/bcrypt qua pwdlib
- pytest + httpx cho API test

### Hạ tầng / chất lượng
- Docker Compose cho frontend, backend, PostgreSQL khi chạy local
- GitHub Actions: chạy test backend + build frontend (`.github/workflows/ci.yml` đã thêm ở local Tuần 4, chỉ chạy khi push lên GitHub)
- Deploy thực tế: một web service duy nhất trên Render (Dockerfile gốc build frontend rồi FastAPI phục vụ file tĩnh) + PostgreSQL Render free; bản live Tuần 3 tại https://hirehub-98sl.onrender.com (commit `7c296c8`)
- Seed data + tài khoản demo cho cả candidate và company

## 3. Cấu trúc repo (monorepo)

```text
hirehub/
├── frontend/
│   ├── src/
│   │   ├── api/            # client + hàm gọi API theo domain
│   │   ├── components/     # UI dùng chung: Button, Input, Modal, Pagination...
│   │   ├── features/       # auth, jobs, applications, company
│   │   ├── layouts/        # MainLayout, DashboardLayout
│   │   ├── pages/          # route-level pages
│   │   ├── routes/         # router + ProtectedRoute theo role
│   │   ├── hooks/
│   │   └── utils/
│   ├── Dockerfile
│   └── package.json
├── backend/
│   ├── app/
│   │   ├── api/routes/     # auth, users, companies, jobs, applications
│   │   ├── core/           # config, security, dependencies
│   │   ├── db/             # session, base
│   │   ├── models/         # SQLAlchemy models
│   │   ├── schemas/        # Pydantic schemas
│   │   ├── services/       # business logic (không nhồi vào route)
│   │   └── main.py
│   ├── alembic/
│   ├── tests/
│   ├── Dockerfile
│   └── requirements.txt    # hoặc pyproject.toml
├── docker-compose.yml
├── .env.example
└── README.md
```

Nguyên tắc: route chỉ nhận request/trả response; logic nghiệp vụ nằm ở `services/`; truy vấn DB qua SQLAlchemy session được inject bằng dependency.

## 4. Database schema

### users
| Cột | Kiểu | Ghi chú |
|---|---|---|
| id | UUID / bigint PK | |
| email | varchar, unique, index | đăng nhập bằng email |
| password_hash | varchar | không bao giờ lưu plain text |
| full_name | varchar | |
| role | enum: candidate, company | phân quyền |
| is_active | boolean | |
| created_at, updated_at | timestamptz | |

### candidate_profiles
| Cột | Kiểu | Ghi chú |
|---|---|---|
| id | PK | |
| user_id | FK users, unique | 1-1 với users |
| headline | varchar | vd: "Frontend Developer" |
| bio | text | |
| location | varchar | |
| resume_url | varchar nullable | CV mặc định |
| created_at, updated_at | timestamptz | |

### companies
| Cột | Kiểu | Ghi chú |
|---|---|---|
| id | PK | |
| owner_id | FK users, unique | user role=company |
| name | varchar, index | |
| description | text | |
| website | varchar nullable | |
| location | varchar | |
| logo_url | varchar nullable | |
| created_at, updated_at | timestamptz | |

### jobs
| Cột | Kiểu | Ghi chú |
|---|---|---|
| id | PK | |
| company_id | FK companies, index | |
| title | varchar, index | |
| description | text | |
| location | varchar, index | |
| job_type | enum: full_time, part_time, remote, internship | |
| experience_level | enum: intern, junior, mid, senior | |
| salary_min, salary_max | integer nullable | validate min <= max |
| status | enum: draft, published, closed | chỉ published mới hiện công khai |
| application_deadline | date nullable | |
| created_at, updated_at | timestamptz | |

### skills + job_skills
- `skills`: id PK, name varchar unique (React, Python, PostgreSQL...)
- `job_skills`: job_id FK, skill_id FK, PK ghép (job_id, skill_id) — quan hệ nhiều-nhiều.

### applications
| Cột | Kiểu | Ghi chú |
|---|---|---|
| id | PK | |
| job_id | FK jobs, index | |
| candidate_id | FK users, index | |
| cover_letter | text nullable | |
| status | enum: pending, reviewing, interview, offer, rejected | state machine ở service: pending→reviewing→interview→offer, rejected từ mọi trạng thái chưa kết thúc, offer/rejected là cuối, chuyển sai 409 |
| cv_filename, cv_content_type, cv_size_bytes, cv_sha256, cv_data, cv_snapshotted_at | nullable (migration 0005) | snapshot CV tại thời điểm nộp; nộp khi chưa có CV thì để trống vĩnh viễn |
| created_at, updated_at | timestamptz | |
| | unique (job_id, candidate_id) | chống nộp trùng ở tầng DB |

### saved_jobs
- candidate_id FK, job_id FK, created_at; PK ghép (candidate_id, job_id).

### candidate_cvs (CV hiện hành của ứng viên, Tuần 3)
- id PK, candidate_id FK users unique, filename, content_type, size_bytes, data (BYTEA), uploaded_at.
- Lưu bytes trong PostgreSQL vì filesystem Render free là ephemeral; giới hạn PDF 2 MB ở API.
  Production nên chuyển sang object storage (S3/Cloudinary) và chỉ giữ object key + metadata.
- Đây là CV hiện hành; mỗi lần nộp hồ sơ, CV được snapshot vào `applications` (migration `0005`) nên thay/xóa CV hiện hành không ảnh hưởng hồ sơ đã nộp.

### refresh_tokens (nếu làm refresh rotation)
- id PK, user_id FK, token_hash unique, expires_at, revoked_at nullable, created_at.
- Chỉ lưu hash của refresh token, không lưu token gốc.

Index cần có: `jobs(status, created_at)`, `jobs(location)`, `applications(job_id, status)`, `applications(candidate_id)`. Tìm kiếm theo title dùng `ILIKE` ở MVP; nâng cấp PostgreSQL full-text search ở v2.

## 5. API endpoints (MVP)

### Auth
- `POST /api/auth/register` — đăng ký (chọn role candidate/company)
- `POST /api/auth/login` — trả access token (rate limit mặc định 20 lần/5 phút/IP, vượt ngưỡng 429 + `Retry-After`; `POST /api/auth/register` 20 lần/giờ/IP)
- `POST /api/auth/refresh`, `POST /api/auth/logout` — chưa triển khai (hướng phát triển)
- `GET /api/auth/me`

### Jobs (public + company)
- `GET /api/jobs?search=&location=&job_type=&skill=&salary_min=&page=&page_size=` — chỉ job published, có phân trang
- `GET /api/jobs/{id}`
- `POST /api/jobs` — company only
- `PATCH /api/jobs/{id}` — chỉ chủ tin
- `DELETE /api/jobs/{id}` — chỉ chủ tin
- `GET /api/company/jobs` — tin của công ty mình (kèm draft/closed)
- `GET /api/company/jobs/{id}` — chi tiết tin của mình kể cả draft (phục vụ trang sửa)
- `GET /api/skills`

### Applications
- `POST /api/jobs/{id}/applications` — candidate nộp hồ sơ (JSON `cover_letter` tùy chọn; snapshot CV hiện hành vào hồ sơ), nộp trùng/hết hạn nộp 409 (ngày hạn chót UTC vẫn nộp được), tin draft/closed 404
- `GET /api/candidate/applications` — hồ sơ của mình (lọc status, phân trang); `DELETE /api/candidate/applications/{id}` rút hồ sơ khi còn pending
- `GET /api/company/jobs/{id}/applications` — ứng viên của một tin (chỉ chủ tin)
- `GET /api/company/applications/{id}` — chi tiết hồ sơ (chỉ chủ tin)
- `PATCH /api/applications/{id}/status` — company cập nhật trạng thái theo state machine, chuyển không hợp lệ 409, gửi lại trạng thái hiện tại 200 idempotent (alias `/api/company/applications/{id}/status`)
- `GET /api/candidate/applied-job-ids` — job đã nộp, để UI hiện trạng thái

### Profile / saved jobs / dashboard
- `GET|PATCH /api/candidate/profile`
- `GET|PATCH /api/company/profile`
- `POST /api/jobs/{id}/save`, `DELETE /api/jobs/{id}/save` (idempotent), `GET /api/candidate/saved-jobs`, `GET /api/candidate/saved-job-ids`
- `POST`/`PUT|GET|DELETE /api/candidate/cv`, `GET /api/candidate/cv/download` — CV PDF tối đa 2 MB lưu trong PostgreSQL, validate cấu trúc thật bằng pypdf (chặn file giả/truncated, PDF mã hóa, JavaScript/embedded file)
- `GET /api/company/applications/{id}/cv` — chủ tin tải bản CV snapshot đính kèm hồ sơ lúc nộp (hồ sơ nộp khi chưa có CV → 404)
- `GET /api/company/dashboard` — tổng tin theo trạng thái, tổng hồ sơ theo trạng thái, hồ sơ gần đây
- `GET /api/candidate/dashboard` — tổng hồ sơ theo trạng thái, việc đã lưu, tình trạng CV

Quy ước lỗi: trả HTTP status đúng (400/401/403/404/409 khi nộp trùng) kèm body `{ "detail": "..." }` nhất quán. Danh sách luôn trả `{ items, total, page, page_size }`.

## 6. Frontend pages

- `/` — trang chủ + tìm kiếm nhanh + job mới nhất
- `/jobs` — danh sách, bộ lọc, phân trang (đồng bộ filter lên URL query)
- `/jobs/:id` — chi tiết, nút Lưu / Nộp hồ sơ
- `/login`, `/register`
- Candidate: `/candidate/applications`, `/candidate/saved-jobs`, `/candidate/profile`
- Company: `/company/dashboard`, `/company/jobs`, `/company/jobs/new`, `/company/jobs/:id/applications`, `/company/profile`

Mỗi trang phải có đủ 4 trạng thái: loading (skeleton), empty, error, success. Đây là điểm cộng lớn khi review UI.

## 7. Roadmap 4 tuần

### Tuần 1 — Nền móng + Auth ✅ (đã xong, trừ refresh token)
- [x] Khởi tạo monorepo, Docker Compose chạy PostgreSQL
- [x] FastAPI skeleton, config từ .env, kết nối DB, Alembic migration đầu tiên
- [x] Models users/candidate_profiles/companies
- [x] Register/login/me + hash mật khẩu Argon2 + phân quyền theo role (refresh/logout: chưa làm, access token lưu localStorage — hướng phát triển)
- [x] React skeleton: router, layout, trang login/register, ProtectedRoute
- **Done khi:** đăng ký 2 role, đăng nhập, reload trang vẫn giữ phiên. → Đã đạt.

### Tuần 2 — Jobs ✅ (đã xong)
- [x] Models jobs/skills/job_skills + seed skills và job mẫu (13 skills, 5 job published, idempotent)
- [x] API CRUD job + kiểm tra quyền sở hữu (candidate/company khác bị 403, draft/closed không lộ public)
- [x] API list job: search, filter, sort, pagination
- [x] UI danh sách + chi tiết job, filter đồng bộ URL
- [x] UI company tạo/sửa/đóng tin (kèm xóa, danh sách tin của mình, trang chủ hiện job mới nhất)
- **Done khi:** company đăng tin, candidate tìm thấy tin bằng bộ lọc. → Đã kiểm chứng bằng backend test (7 test jobs) + frontend build.

### Tuần 3 — Applications ✅ (đã xong, đã push GitHub commit `7c296c8`, đã deploy live Render)
- [x] Model applications/saved_jobs/candidate_cvs + unique chống nộp trùng, migration `0004` (đã test upgrade → downgrade 0003 → upgrade trên SQLite)
- [x] Upload CV: chỉ nhận PDF thật (content-type + magic bytes + parse cấu trúc bằng pypdf, chặn mã hóa/JavaScript/embedded file), giới hạn 2 MB, lưu bytes trong PostgreSQL vì filesystem Render free ephemeral (production: object storage S3/Cloudinary)
- [x] Snapshot CV vào từng hồ sơ khi nộp (migration `0005`, cột nullable, không backfill hồ sơ cũ); chặn nộp sau `application_deadline` (409, lưu việc hết hạn vẫn được); state machine trạng thái hồ sơ (chuyển sai 409)
- [x] Candidate nộp hồ sơ kèm thư ứng tuyển, xem/rút hồ sơ, lưu/bỏ lưu job, trang hồ sơ ứng tuyển + việc đã lưu
- [x] Company xem ứng viên + chi tiết hồ sơ, tải CV ứng viên, đổi trạng thái, dashboard thống kê; candidate dashboard tổng quan
- **Done khi:** chạy trọn luồng nộp → duyệt → phỏng vấn bằng tài khoản demo. → Đã kiểm chứng bằng 11 test applications (tổng 30 backend test pass tại thời điểm Tuần 3) + frontend build + migration `0005` upgrade/downgrade/upgrade trên SQLite; đã push GitHub (commit `7c296c8`) và deploy live trên Render https://hirehub-98sl.onrender.com.

### Tuần 4 — Hoàn thiện portfolio (đã push/deploy, CI xanh)
- [x] pytest cho auth, phân quyền, nộp trùng, filter job, saved jobs, CV/snapshot, deadline, state machine, dashboard, rate limiting, hardening (43 test pass ở local)
- [x] Docker hóa frontend/backend, `docker compose up` chạy được từ máy sạch
- [x] GitHub Actions: `.github/workflows/ci.yml` chạy pytest backend (Python 3.12) + `npm ci`/`npm run build` frontend (Node 22) + build Docker image khi push/PR vào `main` — đã chạy xanh trên GitHub (run #1, commit `2901558`)
- [x] Rate limiting login/register (theo IP) + apply/upload CV (theo tài khoản): sliding-window in-memory, 429 + `Retry-After`, không tin `X-Forwarded-For`, có test (trade-off: reset khi restart, không chia sẻ giữa nhiều instance, IP proxy/NAT chung một ngưỡng cho auth)
- [x] Hardening: body quá lớn trả 413 sớm; tài nguyên của người khác trả 404 chống dò ID (sai role vẫn 403); race upload CV/rút hồ sơ/đổi trạng thái dùng conditional update/delete + bắt IntegrityError; GET dashboard/danh sách không tạo profile; frontend map lỗi 429/409/413 sang tiếng Việt, token hết hạn tự về login, đổi tài khoản xóa cache, trang 404, `.dockerignore` cho frontend/backend, Dockerfile dùng `npm ci`
- [x] README: sơ đồ kiến trúc Mermaid + gợi ý bullet CV theo số liệu thật
- [x] Deploy Render + seed data + tài khoản demo (https://hirehub-98sl.onrender.com, bản live Tuần 4 commit `352aced` + CI `2901558`)
- [ ] README: ảnh chụp màn hình 3-4 màn hình chính (để dành, không nhúng file binary vào repo ở bước này)
- [x] Push bản Tuần 4 lên GitHub, kiểm chứng CI xanh và Render deploy lại
- **Done khi:** gửi link demo cho người lạ, họ tự dùng được không cần hướng dẫn.

## 8. Khởi tạo nhanh (ngày đầu tiên)

```bash
# Frontend
npm create vite@latest frontend -- --template react
cd frontend
npm install react-router-dom @tanstack/react-query axios react-hook-form zod @hookform/resolvers
# Cài Tailwind theo hướng dẫn Vite plugin của Tailwind ở thời điểm làm

# Backend (từ thư mục gốc)
mkdir backend && cd backend
python -m venv .venv
# kích hoạt venv theo hệ điều hành, rồi:
pip install fastapi "uvicorn[standard]" sqlalchemy alembic "psycopg[binary]" \
  pydantic-settings PyJWT "pwdlib[argon2]" python-multipart email-validator
pip install pytest httpx
```

PostgreSQL chạy bằng Docker Compose, thông tin kết nối để trong `.env` (không commit `.env` thật, chỉ commit `.env.example`).

## 9. Checklist README / portfolio

- [x] Link demo + tài khoản demo candidate/company
- [ ] Ảnh chụp 3-4 màn hình chính
- [x] Sơ đồ kiến trúc Mermaid trong README (React → FastAPI → PostgreSQL, kèm cách gộp một service trên Render)
- [x] Danh sách tính năng và stack
- [x] Cách chạy local bằng Docker Compose
- [x] Link Swagger docs (`/docs`)
- [x] Mục "Quyết định kỹ thuật": lưu CV trong PostgreSQL thay vì đĩa ephemeral, unique constraint chống nộp trùng, phân trang/lọc (JWT + refresh cookie chưa làm)
- [x] Mục "Hướng phát triển": object storage cho CV, refresh cookie, full-text search, email thông báo, gợi ý job theo kỹ năng

## 10. Cách viết vào CV

- "Xây dựng HireHub — nền tảng tuyển dụng fullstack (React, FastAPI, PostgreSQL) với 2 vai trò candidate/company, phân quyền JWT + Argon2, rate limiting login/register, tìm kiếm/lọc/phân trang, nộp hồ sơ theo state machine, upload/snapshot CV PDF và dashboard cho cả hai phía (63 REST operation + 2 WebSocket endpoint, 8 migration Alembic)."
- "Viết 79 test backend bằng pytest, đóng gói Docker Compose, deploy demo công khai trên Render kèm seed data/tài khoản demo; thiết lập workflow GitHub Actions chạy pytest + build frontend (chỉ ghi 'CI xanh' sau khi đã push và workflow chạy thành công trên GitHub)."

(Gợi ý bullet đầy đủ cũng có trong README, mục "Gợi ý bullet cho CV".)

Chỉ ghi số liệu (số test, coverage, số endpoint) khi đã đo thật.

## 11. Ngoài phạm vi MVP (v2)

Thanh toán, AI matching, email thông báo, đăng nhập Google, full-text
search nâng cao. (Chat realtime và admin panel ban đầu nằm ở đây, đã
được kéo lên làm sau khi MVP deploy xong — xem mục 12.)

## 12. Responsive + chat WebSocket + admin (local, chưa push/deploy)

- [x] Responsive toàn frontend: hamburger menu mobile, breakpoint
  420/640/768/1024px, chống tràn ngang, form/dashboard/applicants xếp
  lại cho điện thoại; frontend build OK.
- [x] Chat gắn với từng application (migration `0006`:
  `conversations` unique theo application, `messages` kèm
  `client_message_id` chống trùng và `read_at` cho read receipt).
  Chỉ candidate đã nộp + chủ công ty tham gia được; người khác 404,
  sai role 403, admin đi đường kiểm duyệt riêng. Hồ sơ
  `offer/rejected` thì chat chỉ-đọc lịch sử; rút hồ sơ xóa cascade.
- [x] WebSocket thật: ticket một lần 60 giây gửi qua message đầu tiên
  (không đưa access token vào URL), presence, typing, read receipt,
  heartbeat ping/pong, reconnect backoff + refetch `after_id`, gửi dự
  phòng qua REST, rate limit 60 tin/phút/tài khoản. Connection manager
  in-memory một instance (giới hạn đã ghi trong README).
- [x] Admin (migration `0007`: role `admin` + `admin_audit_logs`):
  dashboard, quản lý/khóa user (chặn login/API/WS, không khóa chính
  mình/tài khoản admin), đóng/mở tin, giám sát hồ sơ/chat metadata,
  xem nội dung chat kiểm duyệt bắt buộc lý do + audit. Không tự đăng
  ký admin; tạo bằng `ADMIN_EMAIL`/`ADMIN_PASSWORD`, script
  `python -m scripts.create_admin`, hoặc admin demo chỉ seed ngoài
  production.
- [x] Kiểm chứng ở local: 59 backend test pass, frontend build OK,
  migration `0001`–`0007` upgrade/downgrade/upgrade trên SQLite, E2E
  uvicorn thật với 2 client WebSocket demo + admin khóa/mở/xem chat.
- [ ] Push/deploy bản responsive + chat + admin khi người dùng nói
  deploy; kiểm chứng CI + Render sau khi đẩy.

## 13. Notifications (local, chưa push/deploy)

- [x] Model `notifications` + migration `0008`: recipient/actor,
  type, title/body, link nội bộ, FK application/job/conversation
  (`SET NULL`), `metadata` JSON đã lọc (không chứa lý do admin/
  email/token), `dedupe_key` unique, `aggregation_key` unique khi
  chat còn chưa đọc, `read_at`/`deleted_at` (xóa mềm để dedupe
  không hồi sinh), `activity_at` cho thứ tự hộp thư; index theo
  recipient + created/activity/read/deleted.
- [x] API cố định: `GET /api/notifications?before_id=&limit=`,
  `GET /api/notifications/unread-count`,
  `POST /api/notifications/{id}/read`,
  `POST /api/notifications/read-all`,
  `DELETE /api/notifications/{id}` (204),
  `POST /api/notifications/ws-ticket` (`{ticket, expires_in}`,
  một lần, TTL 60s, chỉ lưu hash), `WS /api/ws/notifications`
  (auth bằng ticket ở message đầu; `ready`/
  `notification_created`/`notification_updated`/`unread_count`/
  ping-pong; kiểm tra active + role mỗi event). Chỉ người nhận
  truy cập được: guest 401, user khác/admin qua API thường 404.
- [x] Sự kiện tạo trong cùng transaction với hành động gốc,
  publish realtime sau commit (rollback không publish, không tự
  thông báo): `application_created` → chủ công ty,
  `application_status_changed` → ứng viên, `chat_message` →
  người còn lại, `application_withdrawn` → công ty (snapshot
  job/ứng viên, link danh sách ứng viên, không link hồ sơ/
  conversation đã xóa), admin đóng/mở job → chủ công ty, admin
  khóa/mở user → user đó (lưu khi khóa, thấy khi mở khóa; lý do
  kiểm duyệt không lộ vào notification).
- [x] Idempotent/gộp: nộp trùng, gửi lại trạng thái hiện tại,
  retry `client_message_id`, admin no-op không tạo thêm; chat gộp
  một thông báo chưa đọc theo conversation + recipient (cập nhật
  preview/count/`updated_at`), đọc/xóa/đọc chat xong thì tin mới
  tạo dòng mới, recipient đang có socket trong conversation thì
  không tạo. Đóng/mở job và khóa/mở user lặp lại theo chu kỳ vẫn
  thông báo mỗi lần thật (dedupe theo audit row).
- [x] Seed demo notifications idempotent cho candidate/company;
  9 test mới `test_notifications.py` (tổng 68 backend test pass),
  migration `0008` upgrade → downgrade `0007` → upgrade trên
  SQLite. Giới hạn: manager/ticket WebSocket ở bộ nhớ một
  instance như chat; scale ngang cần Redis pub/sub + shared
  ticket store.
- [x] Frontend: chuông + badge unread trên header cả 3 role,
  dropdown desktop/panel mobile, trang `/notifications` phân
  trang/mark-all/xóa, click mark-read + điều hướng link nội bộ,
  WebSocket reconnect + ticket mới + refetch, polling unread
  fallback 30s khi socket lỗi, refetch khi focus/reconnect.
  Chưa push/deploy.

## 14. Phân quyền RBAC cho admin (local, chưa push/deploy)

- [x] Mô hình: loại tài khoản chính candidate/company/admin giữ
  nguyên; RBAC chỉ cho admin. `users.is_super_admin` đúng một tài
  khoản (partial unique index PostgreSQL + SQLite, check constraint
  chỉ admin mới là super) bypass mọi permission check, không cần
  role, không khóa/hạ quyền qua UI/API; chuyển Super Admin chỉ do
  Super Admin hiện tại thực hiện, nguyên tử + audit. Migration
  `0009`/startup chọn admin active cũ nhất làm Super Admin (admin
  production sẵn có giữ toàn quyền), admin phụ không tự được gán
  role. Env/demo admin chỉ thành Super khi chưa có Super.
- [x] Bảng `permissions` (18 quyền granular), `admin_roles`,
  `admin_role_permissions`, `user_admin_roles`: một role nhiều
  quyền, một admin nhiều role, quyền hiệu lực là hợp; đọc từ DB
  mỗi request (thu hồi hiệu lực ngay với token cũ). Mọi endpoint
  admin gắn `require_permission` (khóa/mở user và đóng/mở job tách
  quyền riêng; dashboard lọc danh sách gần đây theo quyền xem).
- [x] Role hệ thống `viewer`/`moderator`/`user_manager`/`auditor`
  seed idempotent (migration + startup), không xóa/đổi slug, chỉ
  Super sửa được. Role tự tạo xóa khi đang gán → 409. Chống leo
  thang: admin thường không cấp quyền mình không có, không tự đổi
  role của mình. Tạo admin phụ qua API (mật khẩu tạm ≥12, hash,
  không tạo Super). Audit: role.create/update/delete,
  admin.create, admin.roles_update, admin.transfer_super.
- [x] Frontend responsive `/admin/roles` (CRUD role, checkbox
  permission theo nhóm) và `/admin/admins` (badge Super Admin,
  tạo admin phụ, gán nhiều role, chuyển Super Admin); menu/nút
  ẩn-disable theo permission, admin chưa có role thấy thông báo
  chưa được cấp quyền.
- [x] Kiểm chứng: 11 test mới `test_rbac.py` (tổng 79 backend test
  pass), frontend build OK, migration `0001`–`0009`
  upgrade/downgrade `0008`/upgrade trên SQLite với admin sẵn có
  (cũ nhất thành Super), E2E uvicorn thật: Super tạo role + admin
  phụ, admin phụ bị chặn audit/roles, thêm role thứ hai mở quyền.
  Chưa push/deploy; chỉ đẩy khi người dùng nói deploy.

## 15. Premium + ví nạp tiền giả lập (local, chưa push/deploy)

- [x] Migration `0010`: `wallets`, `wallet_transactions` (ledger
  bất biến, idempotency), `payment_orders` (provider mock, pending/
  paid/failed/cancelled/expired), `premium_plans`, `subscriptions`,
  `saved_searches`, `job_boosts`, `candidate_skills`; permission
  `billing.view/manage`, `plans.manage` (auditor có billing.view).
  Tiền VND nguyên, conditional update chống double-spend/double
  callback, webhook HMAC khi đặt `PAYMENT_WEBHOOK_SECRET`.
- [x] Gói seed idempotent: Candidate Premium 99k/30 ngày; Company
  Growth 299k (quota 20 tin, 3 boost), Pro 799k (quota 50, 15
  boost); Free company quota 5 tin published active. Gia hạn cộng
  dồn, nâng cấp prorate chênh lệch, hết hạn tự mất quyền.
- [x] Candidate Premium: advanced search (salary range, posted
  within, company, multi-skill any/all, sort relevance/match/
  salary), match score từ `candidate_skills`, saved searches +
  notification realtime khi job mới khớp (dedupe), recommendations,
  badge Premium. Free bị chặn 402 `premium_required` ở backend.
- [x] Company quota enforce khi tạo published/chuyển published/
  admin reopen (402 `quota_exceeded` used/limit), dashboard quota,
  boost 7 ngày bằng credit, featured ưu tiên đầu danh sách.
- [x] Frontend `/premium`, `/wallet` (checkout mock rõ ràng không
  thu tiền thật), `/admin/billing`; header badge Premium + menu
  Ví/Premium; JobsPage khóa advanced filters với banner nâng cấp.
- [x] Kiểm chứng: 8 test mới `test_premium.py` (tổng 87), frontend
  build, migration `0001`–`0010` upgrade/downgrade `0009`/upgrade,
  E2E local candidate/company/admin. Chưa push/deploy; chưa tích
  hợp tiền thật — thay provider thật cần tài khoản merchant +
  credentials của VNPay/MoMo/Stripe.
