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
- JWT: access token ngắn hạn + refresh token trong httpOnly cookie
- Hash mật khẩu bằng Argon2/bcrypt qua pwdlib
- pytest + httpx cho API test

### Hạ tầng / chất lượng
- Docker Compose cho frontend, backend, PostgreSQL khi chạy local
- GitHub Actions: chạy test backend + build frontend
- Deploy: frontend trên Vercel/Netlify, backend + PostgreSQL trên một nền tảng hỗ trợ Docker/PostgreSQL (kiểm tra hạn mức free tier tại thời điểm deploy)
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
| resume_url | varchar | CV nộp cho job này |
| status | enum: submitted, reviewing, interview, offered, rejected | |
| created_at, updated_at | timestamptz | |
| | unique (job_id, candidate_id) | chống nộp trùng ở tầng DB |

### saved_jobs
- candidate_id FK, job_id FK, created_at; PK ghép (candidate_id, job_id).

### refresh_tokens (nếu làm refresh rotation)
- id PK, user_id FK, token_hash unique, expires_at, revoked_at nullable, created_at.
- Chỉ lưu hash của refresh token, không lưu token gốc.

Index cần có: `jobs(status, created_at)`, `jobs(location)`, `applications(job_id, status)`, `applications(candidate_id)`. Tìm kiếm theo title dùng `ILIKE` ở MVP; nâng cấp PostgreSQL full-text search ở v2.

## 5. API endpoints (MVP)

### Auth
- `POST /api/auth/register` — đăng ký (chọn role candidate/company)
- `POST /api/auth/login` — trả access token, set refresh cookie
- `POST /api/auth/refresh`
- `POST /api/auth/logout`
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
- `POST /api/jobs/{id}/applications` — candidate nộp hồ sơ (multipart: cover_letter + file CV)
- `GET /api/candidate/applications` — hồ sơ của mình
- `GET /api/company/jobs/{id}/applications` — ứng viên của một tin
- `PATCH /api/applications/{id}/status` — company cập nhật trạng thái

### Profile / saved jobs / dashboard
- `GET|PATCH /api/candidate/profile`
- `GET|PATCH /api/company/profile`
- `POST /api/jobs/{id}/save`, `DELETE /api/jobs/{id}/save`, `GET /api/candidate/saved-jobs`
- `GET /api/company/dashboard` — tổng tin, tổng hồ sơ, hồ sơ theo trạng thái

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

### Tuần 1 — Nền móng + Auth
- [ ] Khởi tạo monorepo, Docker Compose chạy PostgreSQL
- [ ] FastAPI skeleton, config từ .env, kết nối DB, Alembic migration đầu tiên
- [ ] Models users/candidate_profiles/companies
- [ ] Register/login/refresh/logout/me + hash mật khẩu + phân quyền theo role
- [ ] React skeleton: router, layout, trang login/register, ProtectedRoute
- **Done khi:** đăng ký 2 role, đăng nhập, reload trang vẫn giữ phiên.

### Tuần 2 — Jobs ✅ (đã xong)
- [x] Models jobs/skills/job_skills + seed skills và job mẫu (13 skills, 5 job published, idempotent)
- [x] API CRUD job + kiểm tra quyền sở hữu (candidate/company khác bị 403, draft/closed không lộ public)
- [x] API list job: search, filter, sort, pagination
- [x] UI danh sách + chi tiết job, filter đồng bộ URL
- [x] UI company tạo/sửa/đóng tin (kèm xóa, danh sách tin của mình, trang chủ hiện job mới nhất)
- **Done khi:** company đăng tin, candidate tìm thấy tin bằng bộ lọc. → Đã kiểm chứng bằng 19 backend test (7 test jobs) + frontend build.

### Tuần 3 — Applications
- [ ] Model applications/saved_jobs + unique chống nộp trùng
- [ ] Upload CV: chỉ nhận PDF, giới hạn dung lượng, lưu local khi dev / object storage khi deploy
- [ ] Candidate nộp hồ sơ, xem trạng thái, lưu job
- [ ] Company xem ứng viên, đổi trạng thái, dashboard thống kê
- **Done khi:** chạy trọn luồng nộp → duyệt → phỏng vấn bằng tài khoản demo.

### Tuần 4 — Hoàn thiện portfolio
- [ ] pytest cho auth, phân quyền, nộp trùng, filter job
- [ ] Docker hóa frontend/backend, `docker compose up` chạy được từ máy sạch
- [ ] GitHub Actions: test + build
- [ ] Deploy + seed data + tài khoản demo
- [ ] README: ảnh chụp, tính năng, kiến trúc, cách chạy, tài khoản demo, quyết định kỹ thuật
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

- [ ] Link demo + tài khoản demo candidate/company
- [ ] Ảnh chụp 3-4 màn hình chính
- [ ] Sơ đồ kiến trúc đơn giản (React → FastAPI → PostgreSQL)
- [ ] Danh sách tính năng và stack
- [ ] Cách chạy local bằng Docker Compose
- [ ] Link Swagger docs (`/docs`)
- [ ] Mục "Quyết định kỹ thuật": vì sao JWT + refresh cookie, vì sao unique constraint chống nộp trùng, cách phân trang/lọc
- [ ] Mục "Hướng phát triển": full-text search, email thông báo, gợi ý job theo kỹ năng

## 10. Cách viết vào CV

- "Xây dựng HireHub — nền tảng tuyển dụng fullstack (React, FastAPI, PostgreSQL) với 2 vai trò người dùng, phân quyền JWT, tìm kiếm/lọc/phân trang, upload CV và dashboard quản lý ứng viên."
- "Đóng gói bằng Docker Compose, viết API test bằng pytest, CI bằng GitHub Actions và deploy bản demo công khai kèm dữ liệu mẫu."

Chỉ ghi số liệu (số test, coverage, số endpoint) khi đã đo thật.

## 11. Ngoài phạm vi MVP (v2)

Chat realtime, thanh toán, AI matching, email thông báo, đăng nhập Google, admin panel, full-text search nâng cao. Ghi vào README là hướng phát triển, không làm trước khi MVP deploy xong.
