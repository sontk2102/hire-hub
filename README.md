# HireHub

Nền tảng tuyển dụng Fullstack — project portfolio với **ReactJS + Python/FastAPI + PostgreSQL**.

- Frontend: ReactJS, Vite, React Router, TanStack Query, Tailwind CSS, React Hook Form + Zod
- Backend: FastAPI, SQLAlchemy, Alembic, Pydantic, JWT, hash mật khẩu Argon2
- Database: PostgreSQL
- Hạ tầng: Docker Compose

## Tính năng đã có

- Đăng ký / đăng nhập / `GET /api/auth/me` với 2 vai trò `candidate` và `company`
- Phân quyền theo role ở backend (`require_role`) và frontend (`ProtectedRoute`)
- Health check: `GET /api/health`, `GET /api/health/db`
- Hồ sơ ứng viên/công ty: `GET|PATCH /api/candidate/profile`, `GET|PATCH /api/company/profile` (tự tạo profile khi đăng ký)
- **Jobs (Tuần 2):** models `jobs`, `skills`, `job_skills` (quan hệ nhiều-nhiều), trạng thái `draft/published/closed`, validate khoảng lương
- API việc làm: tìm kiếm theo tiêu đề/mô tả/công ty, lọc địa điểm/loại hình/kinh nghiệm/kỹ năng/mức lương, sắp xếp mới nhất, phân trang `{items, total, page, page_size}`
- Company đăng/sửa/đóng/xóa tin của mình (kiểm tra quyền sở hữu ở backend); tin draft/closed không lộ ra public
- UI: trang chủ hiển thị việc mới nhất, `/jobs` lọc đồng bộ URL query, `/jobs/:id` chi tiết, `/company/jobs` quản lý tin (tạo/sửa/đăng/đóng/xóa)
- Migration `0001`–`0003` (users, profiles, jobs/skills); 19 API test bằng pytest
- Seed demo khi `SEED_DEMO_DATA=true` (bật sẵn trên Render): tài khoản demo, 13 kỹ năng và 5 tin tuyển dụng mẫu; chạy lại không tạo trùng

## Cách chạy nhanh nhất: Docker Compose

Yêu cầu: Docker Desktop (hoặc Docker Engine + Compose plugin).

```bash
cp .env.example .env   # Windows: copy .env.example .env
docker compose up --build
```

- Frontend: http://localhost:5173
- API docs (Swagger): http://localhost:8000/docs
- Backend tự chạy `alembic upgrade head` khi khởi động.

Dừng: `docker compose down` (thêm `-v` nếu muốn xóa luôn dữ liệu PostgreSQL).

## Chạy local không Docker (để dev)

### 1. PostgreSQL

Chỉ chạy database bằng Docker, code chạy trên máy:

```bash
docker compose up -d db
```

### 2. Backend

```bash
cd backend
python -m venv .venv
# macOS/Linux: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
alembic upgrade head
uvicorn app.main:app --reload
```

API tại http://localhost:8000, docs tại http://localhost:8000/docs.
Mặc định backend kết nối `postgresql+psycopg://hirehub:hirehub@localhost:5432/hirehub`;
đổi bằng biến môi trường `DATABASE_URL` hoặc file `backend/.env`.

### 3. Frontend

```bash
cd frontend
npm install
npm run dev
```

Frontend tại http://localhost:5173. Vite tự proxy `/api` sang `http://localhost:8000`.

## API việc làm (Jobs)

| Endpoint | Quyền | Mô tả |
| --- | --- | --- |
| `GET /api/jobs` | Public | Chỉ tin `published`; query: `search`, `location`, `job_type`, `experience_level`, `skill`, `salary_min` (VND/tháng, “trả ít nhất”), `page`, `page_size` |
| `GET /api/jobs/{id}` | Public | Chi tiết tin `published` (draft/closed trả 404) |
| `GET /api/skills` | Public | Danh sách kỹ năng |
| `POST /api/jobs` | Company | Tạo tin (kèm `skills: ["React", ...]`, tự tạo kỹ năng mới, chuẩn hóa không trùng hoa/thường) |
| `PATCH /api/jobs/{id}` | Chủ tin | Sửa tin, đổi trạng thái draft/published/closed |
| `DELETE /api/jobs/{id}` | Chủ tin | Xóa tin |
| `GET /api/company/jobs` | Company | Tin của công ty mình (kèm draft/closed), lọc `status`, phân trang |
| `GET /api/company/jobs/{id}` | Chủ tin | Chi tiết tin của mình (kể cả draft, dùng cho trang sửa) |

Response của job gồm thông tin tóm tắt công ty (`company`) và danh sách `skills`. Lương lưu theo VND/tháng.

Tin mẫu khi bật seed: Fullstack Developer (ReactJS + FastAPI) tại TP. Hồ Chí Minh, Frontend Developer remote, Senior Backend Developer (Python) tại Hà Nội, Java Backend Intern tại Đà Nẵng, Part-time Node.js Developer — đều thuộc công ty demo `TechDemo Vietnam`.

## Chạy test

```bash
cd backend
pytest
```

Test dùng SQLite in-memory nên không cần PostgreSQL đang chạy.

## Cấu trúc thư mục

```text
hirehub/
├── frontend/          # ReactJS + Vite
│   └── src/
│       ├── api/       # client + hàm gọi API
│       ├── features/  # auth (context), sau này: jobs, applications
│       ├── layouts/   # MainLayout
│       ├── pages/     # Home, Jobs, JobDetail, CompanyJobs, Login, Register, Profile
│       ├── components/ # JobCard dùng chung
│       └── routes/    # ProtectedRoute
├── backend/           # FastAPI
│   ├── app/
│   │   ├── api/       # routes + dependencies (phân quyền)
│   │   ├── core/      # config, security (JWT, hash)
│   │   ├── db/        # engine, session, Base
│   │   ├── models/    # SQLAlchemy models
│   │   ├── schemas/   # Pydantic schemas
│   │   └── services/  # business logic
│   ├── alembic/       # migrations
│   └── tests/
└── docker-compose.yml
```

## Bước tiếp theo (theo kế hoạch 4 tuần)

1. ~~Tuần 2: jobs/skills, CRUD tin, tìm kiếm/lọc/phân trang, UI danh sách + chi tiết + quản lý tin.~~ (đã xong)
2. Tuần 3: `applications`, `saved_jobs`; upload CV (PDF, giới hạn dung lượng); dashboard công ty.
3. Tuần 4: thêm test, GitHub Actions, deploy + seed data + tài khoản demo, hoàn thiện README này với ảnh chụp màn hình và link demo.

> Lưu ý bảo mật: đổi `SECRET_KEY` và mật khẩu PostgreSQL trong `.env` trước khi deploy. Access token hiện lưu ở `localStorage` cho đơn giản; khi làm refresh token, hãy chuyển sang httpOnly cookie.

## Deploy demo lên Render (miễn phí)

Repo đã có sẵn `render.yaml` (Blueprint) và `Dockerfile` ở thư mục gốc: frontend
được build rồi phục vụ trực tiếp từ FastAPI, nên cả demo chạy trên **một URL duy
nhất** cùng một PostgreSQL miễn phí của Render.

1. Đẩy code lên GitHub.
2. Tạo tài khoản [Render](https://render.com) (đăng nhập bằng GitHub cho nhanh).
3. Trong Render Dashboard: **New → Blueprint**, chọn repo HireHub, bấm **Apply**.
4. Chờ build xong, mở URL dạng `https://hirehub-xxxx.onrender.com`.

Tài khoản demo (tự tạo khi deploy, mật khẩu chung `Demo1234!`):

| Vai trò | Email |
| --- | --- |
| Ứng viên | `candidate@hirehub.demo` |
| Công ty | `company@hirehub.demo` |

Trang đăng nhập có nút bấm điền sẵn 2 tài khoản này. Đây là tài khoản công khai
cho demo portfolio — đừng bật `SEED_DEMO_DATA` ở môi trường chứa dữ liệu thật.

Lưu ý gói free: web service ngủ sau 15 phút không có truy cập (lần mở đầu chờ
khoảng 1 phút), PostgreSQL free hết hạn sau 30 ngày. Đủ cho demo portfolio,
chưa phải production.
