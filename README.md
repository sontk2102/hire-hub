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
- **Applications (Tuần 3):** ứng viên nộp hồ sơ kèm thư ứng tuyển (chống nộp trùng bằng unique constraint + trả 409, không nộp được tin draft/closed, hết hạn nộp trả 409 — ngày hạn chót theo UTC vẫn nộp được), theo dõi trạng thái theo state machine `pending → reviewing → interview → offer`, `rejected` tới được từ mọi trạng thái chưa kết thúc, `offer/rejected` là trạng thái cuối (chuyển sai trả 409, gửi lại trạng thái hiện tại là idempotent), rút hồ sơ khi còn `pending`; công ty xem ứng viên của tin mình và cập nhật trạng thái (dropdown chỉ hiện trạng thái kế tiếp hợp lệ)
- **Saved jobs:** lưu/bỏ lưu việc (idempotent), trang việc đã lưu, nút lưu hiển thị đúng trạng thái ở danh sách + chi tiết
- **Upload CV:** chỉ nhận PDF tối đa 2 MB (kiểm tra content-type, magic bytes `%PDF-` và cấu trúc PDF thật bằng `pypdf`: parse được, có ít nhất 1 trang, không mã hóa, không JavaScript/file đính kèm), thay/xóa/tải xuống; khi nộp hồ sơ, CV được **snapshot** (bytes + filename/content-type/size/sha256) vào chính hồ sơ đó — thay/xóa CV hiện hành hay tải CV lên sau khi nộp đều không làm thay đổi CV công ty tải được cho hồ sơ đã nộp
- **Dashboard:** công ty xem tổng tin/hồ sơ theo trạng thái + hồ sơ gần đây; ứng viên xem tổng quan hồ sơ, việc đã lưu và tình trạng CV
- Migration `0001`–`0005` (users, profiles, jobs/skills, applications/saved_jobs/candidate_cvs, snapshot CV trên applications); 30 API test bằng pytest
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

## API ứng tuyển, việc đã lưu, CV và dashboard (Tuần 3)

| Endpoint | Quyền | Mô tả |
| --- | --- | --- |
| `POST /api/jobs/{id}/applications` | Candidate | Nộp hồ sơ kèm `cover_letter` (tùy chọn), snapshot CV hiện hành vào hồ sơ; nộp trùng hoặc hết hạn nộp trả 409, tin draft/closed trả 404 |
| `GET /api/candidate/applications` | Candidate | Hồ sơ của mình (kèm tóm tắt job/công ty), lọc `status`, phân trang |
| `DELETE /api/candidate/applications/{id}` | Candidate | Rút hồ sơ của mình khi còn `pending` (đã xử lý trả 409) |
| `GET /api/candidate/applied-job-ids` | Candidate | Danh sách job đã nộp (để UI hiện trạng thái) |
| `GET /api/company/jobs/{id}/applications` | Chủ tin | Ứng viên của một tin, lọc `status`, phân trang |
| `GET /api/company/applications/{id}` | Chủ tin | Chi tiết một hồ sơ ứng tuyển |
| `PATCH /api/applications/{id}/status` | Chủ tin | Cập nhật trạng thái theo state machine `pending→reviewing→interview→offer`, `rejected` từ mọi trạng thái chưa kết thúc, `offer/rejected` là cuối; chuyển không hợp lệ trả 409, gửi lại trạng thái hiện tại trả 200 (có alias `/api/company/applications/{id}/status`) |
| `POST /api/jobs/{id}/save` / `DELETE /api/jobs/{id}/save` | Candidate | Lưu / bỏ lưu việc, đều idempotent; chỉ lưu được tin `published` |
| `GET /api/candidate/saved-jobs` | Candidate | Việc đã lưu, phân trang |
| `GET /api/candidate/saved-job-ids` | Candidate | Danh sách job đã lưu (để UI hiện trạng thái nút lưu) |
| `POST`/`PUT /api/candidate/cv` | Candidate | Tải lên/thay CV PDF (multipart, tối đa 2 MB) |
| `GET /api/candidate/cv` | Candidate | Metadata CV (tên file, dung lượng, thời gian tải), không kèm nội dung file |
| `DELETE /api/candidate/cv` | Candidate | Xóa CV |
| `GET /api/candidate/cv/download` | Candidate | Tải CV của chính mình |
| `GET /api/company/applications/{id}/cv` | Chủ tin | Tải bản CV snapshot đính kèm hồ sơ lúc nộp (không phải CV hiện hành của ứng viên); hồ sơ nộp khi chưa có CV trả 404 |
| `GET /api/company/dashboard` | Company | Tổng tin theo trạng thái, tổng hồ sơ theo trạng thái, 5 hồ sơ gần đây |
| `GET /api/candidate/dashboard` | Candidate | Tổng hồ sơ theo trạng thái, số việc đã lưu, đã có CV chưa, hồ sơ gần đây |

Trang frontend tương ứng: `/candidate/applications`, `/candidate/saved-jobs`,
`/company/dashboard`, `/company/jobs/:id/applications`,
`/company/applications/:id`, quản lý CV ở `/profile` và ngay trong form nộp
hồ sơ ở `/jobs/:id`.

### Quyết định kỹ thuật: lưu CV ở đâu?

Filesystem của Render gói free là **ephemeral** (mất khi service restart/redeploy),
nên CV không lưu trên đĩa local. Thay vào đó, nội dung CV được lưu dạng bytes
trong PostgreSQL (bảng `candidate_cvs`, cột `data` kiểu BYTEA, kèm metadata
`filename/content_type/size_bytes/uploaded_at`), mỗi ứng viên một CV hiện hành,
giới hạn 2 MB. Cách này phù hợp cho demo portfolio: bền qua redeploy, không cần
thêm dịch vụ ngoài, và quyền tải xuống kiểm tra ở backend (chủ CV hoặc công ty
sở hữu tin mà ứng viên đã nộp). Các endpoint danh sách/chi tiết chỉ trả
`has_cv`/metadata, không bao giờ trả nội dung file.

Mỗi lần nộp hồ sơ, CV hiện hành được snapshot nguyên vẹn vào bảng
`applications` (cột `cv_data` BYTEA + `cv_filename/cv_content_type/
cv_size_bytes/cv_sha256/cv_snapshotted_at`, migration `0005`): công ty luôn
tải đúng bản CV ứng viên gửi lúc nộp, kể cả khi ứng viên sau đó thay/xóa CV,
và hồ sơ nộp khi chưa có CV sẽ không bao giờ có CV bổ sung về sau. Hồ sơ tạo
trước migration `0005` không có snapshot (cột nullable, cố ý không backfill
từ CV hiện hành vì không biết lúc nộp ứng viên đã có CV hay chưa) nên
`has_cv=false` và tải CV trả 404. Download CV trả kèm
`Cache-Control: private, no-store`. Giới hạn cần biết: lưu file trong
database (kể cả snapshot nhân bản theo từng hồ sơ) không phù hợp khi lượng
người dùng/file lớn. Hướng production: chuyển sang object storage
(S3/Cloudinary), các bảng chỉ giữ object key + metadata, tải xuống qua
signed URL có thời hạn.

Validate PDF dùng `pypdf` để parse cấu trúc thật (không chỉ magic bytes):
file giả/truncated, PDF mã hóa, PDF không có trang, PDF chứa JavaScript
hoặc embedded file đều bị trả 422.

Các quyết định khác: chống nộp trùng bằng unique constraint
`(job_id, candidate_id)` ở tầng DB (service dịch thành 409); tin draft/closed
trả 404 với ứng viên giống hệt tin không tồn tại để không lộ tin nháp; danh sách
luôn trả `{items, total, page, page_size}`.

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
│       ├── pages/     # Home, Jobs, JobDetail, CompanyJobs/Dashboard/Applicants,
│       │              # CandidateApplications, SavedJobs, Login, Register, Profile
│       ├── components/ # JobCard, SaveJobButton, CvManager, ApplicationStatus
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
2. ~~Tuần 3: `applications`, `saved_jobs`; upload CV (PDF, giới hạn dung lượng); dashboard công ty + ứng viên.~~ (đã xong ở local, gồm snapshot CV theo hồ sơ, chặn nộp sau hạn, state machine trạng thái và validate PDF bằng pypdf; **chưa push/deploy** — bản live hiện tại vẫn là Tuần 2, xem mục API Tuần 3 ở trên)
3. Tuần 4: GitHub Actions (test backend + build frontend), ảnh chụp màn hình cho README, kiểm chứng lại bản deploy sau khi đẩy code Tuần 3 lên GitHub (Render tự deploy lại).

> Lưu ý bảo mật: đổi `SECRET_KEY` và mật khẩu PostgreSQL trong `.env` trước khi deploy. Access token hiện lưu ở `localStorage` cho đơn giản; khi làm refresh token, hãy chuyển sang httpOnly cookie.

## Deploy demo lên Render (miễn phí)

Repo đã có sẵn `render.yaml` (Blueprint) và `Dockerfile` ở thư mục gốc: frontend
được build rồi phục vụ trực tiếp từ FastAPI, nên cả demo chạy trên **một URL duy
nhất** cùng một PostgreSQL miễn phí của Render.

1. Đẩy code lên GitHub.
2. Tạo tài khoản [Render](https://render.com) (đăng nhập bằng GitHub cho nhanh).
3. Trong Render Dashboard: **New → Blueprint**, chọn repo HireHub, bấm **Apply**.
4. Chờ build xong, mở URL dạng `https://hirehub-xxxx.onrender.com`.

Bản demo hiện tại: https://hirehub-98sl.onrender.com (Swagger tại
https://hirehub-98sl.onrender.com/docs).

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

## Hướng phát triển

- Chuyển CV sang object storage (S3/Cloudinary) + signed URL, snapshot CV theo từng lần nộp hồ sơ
- Refresh token trong httpOnly cookie (hiện chỉ có access token ngắn hạn ở `localStorage`)
- GitHub Actions chạy pytest + build frontend; ảnh chụp màn hình trong README
- PostgreSQL full-text search, email thông báo khi trạng thái hồ sơ thay đổi, gợi ý job theo kỹ năng
