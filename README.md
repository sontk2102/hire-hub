# HireHub

Nền tảng tuyển dụng Fullstack — project portfolio với **ReactJS + Python/FastAPI + PostgreSQL**.

- Frontend: ReactJS, Vite, React Router, TanStack Query, Tailwind CSS, React Hook Form + Zod
- Backend: FastAPI, SQLAlchemy, Alembic, Pydantic, JWT, hash mật khẩu Argon2
- Database: PostgreSQL
- Hạ tầng: Docker Compose (local), Render (demo, một service duy nhất phục vụ cả frontend lẫn API), GitHub Actions CI (`.github/workflows/ci.yml`)
- Demo live: https://hirehub-98sl.onrender.com — bản live hiện tại gồm responsive, chat WebSocket và màn quản trị admin (commit `0ab8ce4`, CI xanh). Notifications trong repo này đang ở local, chưa push/deploy tại thời điểm cập nhật README này.

## Tính năng đã có

- Đăng ký / đăng nhập / `GET /api/auth/me` với vai trò `candidate`/`company`; vai trò `admin` tách biệt cho màn quản trị (không tự đăng ký được, xem mục Admin)
- Rate limiting: `POST /api/auth/login` (mặc định 20 lần/5 phút/IP), `POST /api/auth/register` (20 lần/giờ/IP), nộp hồ sơ (30 lần/giờ/tài khoản) và upload CV (20 lần/giờ/tài khoản): vượt ngưỡng trả 429 kèm `Retry-After`, đếm riêng từng endpoint, chỉnh được qua biến môi trường (xem trade-off ở mục lưu ý bảo mật). Body request quá lớn bị chặn sớm bằng 413 (CV tối đa 2 MB + overhead multipart; JSON tối đa 256 KB)
- Phân quyền theo role ở backend (`require_role`) và frontend (`ProtectedRoute`); truy cập tin/hồ sơ của người khác trả 404 giống hệt không tồn tại để không dò được ID (sai role vẫn trả 403)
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
- **Chat realtime:** mỗi hồ sơ ứng tuyển có một cuộc trò chuyện riêng giữa ứng viên và công ty, nhắn tin qua WebSocket (typing, online presence, đã đọc, reconnect + đồng bộ lịch sử), badge chưa đọc, giao diện responsive 2 cột desktop / toàn màn hình mobile
- **Admin + RBAC:** dashboard hệ thống, quản lý/khóa người dùng, đóng/mở tin tuyển dụng, giám sát hồ sơ & chat (metadata), xem nội dung chat kiểm duyệt có lý do + audit log; phân quyền RBAC — một Super Admin duy nhất bypass mọi kiểm tra quyền, admin thường phải có permission qua role (một role nhiều quyền, một admin nhiều role), quản lý role/admin phụ tại `/admin/roles` và `/admin/admins`
- **Notifications (local, chưa deploy):** chuông thông báo + trang `/notifications` responsive, hộp thư bền trong DB + WebSocket đẩy realtime cho hồ sơ mới/đổi trạng thái/rút hồ sơ, tin nhắn chat (gộp một thông báo chưa đọc theo conversation), admin đóng/mở tin và khóa/mở tài khoản; dedupe chống thông báo trùng khi retry, chỉ người nhận xem được (người khác kể cả admin qua API thường đều 404)
- **Responsive:** hamburger menu mobile, breakpoint 420/640/768/1024px, chống tràn ngang, form/dashboard/chat/admin xếp lại cho điện thoại
- **Premium + ví (local, chưa deploy):** nạp tiền giả lập (mock), gói Candidate Premium/Company Growth/Pro, quota đăng tin, ghim tin Nổi bật, tìm kiếm nâng cao + match score + saved search alert, admin billing theo RBAC (chi tiết ở mục Premium)
- Migration `0001`–`0010` (users, profiles, jobs/skills, applications/saved_jobs/candidate_cvs, snapshot CV, conversations/messages, role admin + audit log, notifications, RBAC permissions/admin_roles); 79 test backend bằng pytest (auth, phân quyền, jobs/filter, applications/state machine/deadline, saved jobs, CV/snapshot, dashboard, seed, rate limiting, hardening, chat WebSocket, admin, notifications, RBAC)
- Seed demo khi `SEED_DEMO_DATA=true` (bật sẵn trên Render): tài khoản demo candidate/company, 13 kỹ năng, 5 tin tuyển dụng mẫu và một hồ sơ + cuộc trò chuyện mẫu và thông báo demo cho candidate/company; chạy lại không tạo trùng, đọc/xóa rồi seed lại cũng không hồi sinh thông báo demo. Tài khoản admin demo chỉ seed khi **không** phải production

## Kiến trúc

```mermaid
flowchart LR
    subgraph Browser["Trình duyệt"]
        SPA["React SPA<br/>Vite · React Router · TanStack Query<br/>Tailwind CSS · React Hook Form + Zod"]
    end

    subgraph Render["Render — một web service duy nhất (Dockerfile ở gốc repo)"]
        API["FastAPI<br/>routes → services → SQLAlchemy<br/>JWT + Argon2 · rate limiting"]
        STATIC["File tĩnh của frontend<br/>(backend/static, phục vụ bởi FastAPI)"]
    end

    DB[("PostgreSQL<br/>users · profiles · jobs/skills<br/>applications (+ snapshot CV)<br/>conversations/messages · admin_audit_logs · notifications<br/>permissions · admin_roles (RBAC)<br/>saved_jobs · candidate_cvs (BYTEA)")]

    SPA -->|"GET / (HTML/JS/CSS)"| STATIC
    SPA -->|"REST /api/* (Bearer JWT)"| API
    API -->|"SQLAlchemy + Alembic migration"| DB
```

Local dev chạy tách 3 service bằng Docker Compose (frontend đã build phục vụ
bằng nginx :5173, nginx proxy `/api` sang backend :8000, PostgreSQL :5432);
bản demo trên Render gộp
frontend đã build vào cùng service FastAPI nên chỉ có một URL, không cần cấu
hình CORS cho demo. CI (`.github/workflows/ci.yml`) chạy pytest backend +
`npm ci && npm run build` frontend trên mỗi push/PR vào `main` — workflow chỉ
thực sự chạy khi code được push lên GitHub.

## Cách chạy nhanh nhất: Docker Compose

Yêu cầu: Docker Desktop (hoặc Docker Engine + Compose plugin).

```bash
cp .env.example .env   # Windows: copy .env.example .env
docker compose up --build
```

- Frontend: http://localhost:5173
- API docs (Swagger): http://localhost:8000/docs
- Backend tự chạy `alembic upgrade head` khi khởi động.
- Muốn dùng tài khoản demo ở local (nút điền sẵn trên trang đăng nhập):
  đặt `SEED_DEMO_DATA=true` trong `.env` trước khi `docker compose up`
  (mặc định tắt ở local, bật sẵn trên Render). Ở local còn có admin demo
  `admin@hirehub.demo` / `Demo1234!` để mở `/admin` (không seed ở production).

Dừng: `docker compose down` (thêm `-v` nếu muốn xóa luôn dữ liệu PostgreSQL).

## Chạy local không Docker (để dev)

### 1. PostgreSQL

Chỉ chạy database bằng Docker, code chạy trên máy:

```bash
docker compose up -d db
```

### 2. Backend (Python 3.12)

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

### 3. Frontend (Node 22; tối thiểu `^20.19.0 || >=22.12.0`)

```bash
cd frontend
npm ci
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


## Chat realtime theo hồ sơ ứng tuyển (local, chưa deploy)

Mỗi application có đúng một conversation giữa ứng viên đã nộp và chủ
công ty của tin đó; không có chat tự do giữa mọi user. Người không phải
người tham gia nhận 404 giống hệt không tồn tại, sai role nhận 403.
Gửi tin mở khi hồ sơ ở `pending/reviewing/interview`; khi hồ sơ tới
`offer/rejected` cuộc trò chuyện thành chỉ-đọc lịch sử (gửi trả 409).
Rút hồ sơ sẽ xóa application và cascade xóa luôn conversation/messages.

| Endpoint | Quyền | Mô tả |
| --- | --- | --- |
| `POST /api/applications/{id}/conversation` | Người tham gia | Mở/tạo conversation cho hồ sơ (idempotent) |
| `GET /api/conversations` | Candidate/Company | Danh sách hội thoại, tin cuối, số chưa đọc, tìm kiếm, phân trang |
| `GET /api/conversations/{id}` | Người tham gia | Chi tiết hội thoại + ngữ cảnh job/công ty/trạng thái |
| `GET /api/conversations/{id}/messages` | Người tham gia | Lịch sử cursor: `before_id` xem cũ hơn, `after_id` đồng bộ sau reconnect |
| `POST /api/conversations/{id}/messages` | Người tham gia | Gửi tin qua REST (dự phòng khi WebSocket mất kết nối) |
| `POST /api/conversations/{id}/read` | Người tham gia | Đánh dấu đã đọc |
| `GET /api/conversations/unread-count` | Candidate/Company | Tổng tin chưa đọc cho badge |
| `POST /api/conversations/{id}/ws-ticket` | Người tham gia | Ticket WebSocket một lần, hết hạn 60 giây |
| `WS /api/ws/conversations/{id}` | Người tham gia | Realtime: `auth` (ticket) → `ready`, `send_message`, `typing`, `mark_read`, `ping`; server đẩy `message_created`, `message_read`, `typing`, `presence`, `application_status` |

Xác thực WebSocket không đưa access token vào URL (tránh lộ trong log):
client xin ticket bằng Bearer token qua REST rồi gửi ticket làm message
đầu tiên; ticket dùng một lần, gắn với đúng user + conversation và chỉ
lưu dạng hash trong bộ nhớ. Tin nhắn lưu PostgreSQL trước khi đẩy
realtime, chống trùng khi retry bằng `client_message_id`, giới hạn
2000 ký tự và rate limit mặc định 60 tin/phút/tài khoản (REST + WS
chung một bucket, chỉnh qua `CHAT_RATE_LIMIT_*`). Nội dung render dạng
text thuần, không render HTML. Connection manager/ticket ở bộ nhớ một
instance (đủ cho Render free một service; restart thì client tự
reconnect bằng ticket mới và refetch lịch sử, không mất tin đã lưu).

Thử demo chat ở local: bật `SEED_DEMO_DATA=true`, đăng nhập
`candidate@hirehub.demo` và `company@hirehub.demo` ở hai trình duyệt/
tab ẩn danh, mở **Tin nhắn** — đã có sẵn một hồ sơ + cuộc trò chuyện mẫu.

## Màn quản trị admin (local, chưa deploy)

Role `admin` tách biệt candidate/company; đăng ký công khai không tạo
được admin (gửi `role: "admin"` bị 422). Tạo admin bằng một trong ba cách:

1. **Local demo:** bật `SEED_DEMO_DATA=true` khi `ENVIRONMENT` không phải
   `production` → có `admin@hirehub.demo` / `Demo1234!`. Ở production
   seed này cố ý không tạo admin mật khẩu công khai.
2. **Biến môi trường:** đặt `ADMIN_EMAIL` + `ADMIN_PASSWORD` (≥12 ký tự,
   xem `.env.example`); app tạo admin khi khởi động nếu email chưa dùng.
   Không tự thăng quyền tài khoản candidate/company sẵn có và không reset
   mật khẩu admin sẵn có từ env.
3. **Script:** `cd backend && python -m scripts.create_admin admin@example.com "Tên Admin"`
   (mật khẩu nhập bằng getpass; thăng quyền tài khoản sẵn có phải gõ lại
   email để xác nhận).

| Endpoint | Mô tả |
| --- | --- |
| `GET /api/admin/dashboard` | Tổng user theo role, công ty, job/hồ sơ theo trạng thái, conversation/message, dữ liệu gần đây |
| `GET /api/admin/users` | Tìm/lọc user theo role/trạng thái, phân trang |
| `PATCH /api/admin/users/{id}/status` | Khóa/mở khóa (không khóa chính mình/tài khoản admin); khóa chặn đăng nhập, API và chat |
| `GET /api/admin/jobs` | Tìm/lọc tin theo trạng thái/công ty |
| `PATCH /api/admin/jobs/{id}/status` | Đóng tin hoặc mở lại tin đã đóng (không đưa về draft) |
| `GET /api/admin/applications` | Giám sát hồ sơ ứng tuyển (metadata, không kèm CV) |
| `GET /api/admin/conversations` | Giám sát chat ở mức metadata, không có nội dung/preview |
| `POST /api/admin/conversations/{id}/messages` | Xem nội dung để kiểm duyệt; lý do bắt buộc trong body (không nằm trong URL/log) và mọi lần xem đều ghi audit log |
| `GET /api/admin/audit-logs` | Nhật ký hành động admin nhạy cảm |

Frontend: `/admin`, `/admin/users`, `/admin/jobs`, `/admin/moderation`,
`/admin/roles`, `/admin/admins`, `/admin/audit-logs` (responsive, xác
nhận + lý do cho hành động nhạy cảm; menu/nút chỉ hiện theo quyền).
Admin không sửa được nội dung tin nhắn của người dùng và không
tham gia chat qua API người tham gia.

### Phân quyền RBAC cho admin (migration `0009`, local chưa deploy)

Loại tài khoản chính vẫn là `candidate`/`company`/`admin`. RBAC chỉ
áp cho tài khoản `admin`:

- **Đúng một Super Admin** (`users.is_super_admin`, partial unique
  index ở cả PostgreSQL/SQLite) **bypass mọi kiểm tra quyền**, không
  cần role. Không khóa/xóa/hạ quyền được qua UI/API; chỉ Super Admin
  hiện tại mới chuyển được cờ này cho admin active khác
  (`POST /api/admin/admins/{id}/transfer-super-admin`, nguyên tử +
  audit, luôn đúng một người). Migration/startup chọn admin active
  cũ nhất làm Super Admin nếu chưa có, nên admin production sẵn có
  giữ toàn quyền; admin phụ hiện hữu không tự được gán role.
- **Admin thường bắt buộc có permission** qua role: bảng
  `permissions` (18 quyền: `dashboard.view`, `users.view/lock/unlock`,
  `jobs.view/close/reopen`, `moderation.view/view_chat`, `audit.view`,
  `roles.view/create/update/delete/assign`,
  `admins.view/create/update_roles`), `admin_roles`,
  `admin_role_permissions` (một role nhiều quyền) và
  `user_admin_roles` (một admin nhiều role); quyền hiệu lực là hợp
  của mọi role, đọc từ DB mỗi request nên thu hồi có hiệu lực ngay
  với token cũ. Thiếu quyền → 403 ở backend (không chỉ ẩn UI);
  candidate/company 403, guest 401. Dashboard cần `dashboard.view`
  và từng danh sách gần đây vẫn cần quyền xem riêng.
- **Role hệ thống mẫu** (seed idempotent, không xóa/đổi slug được,
  chỉ Super Admin sửa được): `viewer` (chỉ xem), `moderator` (kiểm
  duyệt + đóng/mở tin + xem chat), `user_manager` (khóa/mở user),
  `auditor` (nhật ký + metadata). Role tự tạo: xóa khi đang được gán
  bị chặn 409; admin thường không cấp được quyền mình không có
  (chống leo thang quyền) và không tự đổi role của chính mình.
- API: `GET /api/admin/me/permissions`, `GET /api/admin/permissions`,
  `GET/POST /api/admin/roles`, `GET/PATCH/DELETE /api/admin/roles/{id}`,
  `GET/POST /api/admin/admins` (tạo admin phụ, mật khẩu tạm ≥12 ký tự,
  không tạo Super Admin qua API này), `PUT /api/admin/admins/{id}/roles`.
  Mọi thay đổi role/gán role/tạo admin/chuyển Super Admin đều ghi
  audit log (không chứa mật khẩu/hash). Downgrade `0009` xóa toàn bộ
  dữ liệu RBAC.

## Notifications (local, chưa deploy)

Mỗi sự kiện tạo đúng một dòng bền trong bảng `notifications` cho
người nhận, **trong cùng transaction** với hành động gốc (nộp hồ
sơ, đổi trạng thái, gửi tin nhắn, rút hồ sơ, admin đóng/mở tin
hoặc khóa/mở user): rollback thì không có thông báo, và realtime
chỉ được đẩy sau khi commit thành công. Không tự thông báo cho
chính người thực hiện hành động.

| Endpoint | Quyền | Mô tả |
| --- | --- | --- |
| `GET /api/notifications?before_id=&limit=` | Đã đăng nhập | Hộp thư của chính mình, mới nhất trước, trả `{items, next_before_id, unread_count}` |
| `GET /api/notifications/unread-count` | Đã đăng nhập | `{unread_count}` cho badge |
| `POST /api/notifications/{id}/read` | Người nhận | Đánh dấu đã đọc (idempotent), trả notification |
| `POST /api/notifications/read-all` | Người nhận | Đọc tất cả, trả `{updated, unread_count: 0}` |
| `DELETE /api/notifications/{id}` | Người nhận | Ẩn/xóa khỏi hộp thư của mình (204) |
| `POST /api/notifications/ws-ticket` | Đã đăng nhập | Ticket WebSocket một lần, TTL 60 giây, trả `{ticket, expires_in}` |
| `WS /api/ws/notifications` | Đã đăng nhập | Gửi `{type:"auth",ticket}` đầu tiên; server đẩy `ready`, `notification_created`, `notification_updated`, `unread_count`, `pong` cho `ping` |

Quy tắc chống trùng/gộp: nộp hồ sơ trùng (409), gửi lại trạng
thái hiện tại, retry tin nhắn cùng `client_message_id` và hành
động admin no-op đều không tạo thêm thông báo. Tin nhắn chat gộp
thành **một** thông báo chưa đọc theo conversation + người nhận
(cập nhật preview/`message_count`/`updated_at`); đã đọc/xóa hoặc
đánh dấu chat đã đọc thì tin tiếp theo tạo thông báo mới. Người
nhận đang mở đúng conversation đó thì không tạo thông báo chat.
Rút hồ sơ thông báo cho công ty bằng snapshot tên job/ứng viên và
link danh sách ứng viên của job (không link tới hồ sơ/conversation
đã xóa; các thông báo cũ liên quan cũng được trỏ lại link an
toàn). Admin khóa user vẫn lưu thông báo để khi mở khóa user thấy,
nhưng lý do kiểm duyệt chỉ nằm ở audit log, không vào
title/body/metadata. `metadata` là JSON phẳng đã lọc (chỉ snapshot
an toàn), `link` luôn là đường dẫn nội bộ. Ticket chỉ lưu dạng
hash, gắn với một user; mỗi event WebSocket kiểm tra lại tài
khoản còn active và đúng role, khóa tài khoản sẽ cắt socket
notification ngay. Connection manager/ticket vẫn ở bộ nhớ một
instance như chat (restart thì client reconnect + refetch REST,
không mất thông báo đã lưu).


## Premium, ví và nạp tiền giả lập (migration `0010`, local chưa deploy)

> **Quan trọng:** cổng thanh toán hiện tại là **mock/demo** — không thu
> tiền thật, không nhập/lưu số thẻ. Kiến trúc `payment_orders` +
> webhook ký HMAC sẵn sàng thay bằng VNPay/MoMo/Stripe sau này.

| Gói | Giá | Quyền lợi chính |
| --- | --- | --- |
| Candidate Free | 0đ | Tìm kiếm cơ bản, nộp hồ sơ, chat |
| Candidate Premium | 99.000đ/30 ngày | Tìm kiếm nâng cao (khoảng lương, ngày đăng, công ty, nhiều kỹ năng khớp any/all, sắp xếp relevance/match/lương), match score theo kỹ năng hồ sơ, lưu bộ lọc + thông báo job mới khớp, gợi ý job, huy hiệu Premium |
| Company Free | 0đ | Tối đa **5 tin published đang active** cùng lúc |
| Company Growth | 299.000đ/30 ngày | Quota **20 tin**, 3 lượt ghim Nổi bật 7 ngày |
| Company Pro | 799.000đ/30 ngày | Quota **50 tin**, 15 lượt ghim Nổi bật 7 ngày |

- **Ví + ledger:** mỗi user một ví VND nguyên; mọi cộng/trừ ghi
  `wallet_transactions` bất biến (topup/purchase/refund/adjustment,
  số dư sau giao dịch, idempotency key). Trừ ví bằng conditional
  update chống double-spend; sửa sai bằng giao dịch đảo, không sửa
  ledger cũ.
- **Nạp tiền mock:** mệnh giá 50k/100k/200k/500k/1tr hoặc nhập
  10k–10tr → tạo `payment_orders` pending (hết hạn 30 phút) →
  checkout giả lập bấm thành công/thất bại/hủy. Chỉ chuyển
  pending→paid mới cộng ví đúng một lần; callback trùng không cộng
  hai lần, số tiền lấy từ đơn đã lưu không tin client.
  `POST /api/payments/webhook` nhận callback ký HMAC-SHA256 khi đặt
  `PAYMENT_WEBHOOK_SECRET`.
- **Mua/gia hạn/nâng cấp:** trừ số dư ví, thiếu tiền trả 402 kèm
  hướng dẫn nạp. Gia hạn cộng dồn ngày; nâng cấp Growth→Pro tính
  chênh lệch theo thời gian còn lại, không mất ngày; hết hạn tự mất
  quyền theo thời gian (không cần cron). Hủy tự gia hạn giữ quyền
  đến ngày hết hạn.
- **Enforce ở backend:** advanced search/saved search/recommendations
  của candidate free trả `402 premium_required`; company vượt quota
  khi tạo/đăng/mở lại tin trả `402 quota_exceeded` kèm used/limit
  (draft vẫn tạo được, admin mở lại tin cũng tôn trọng quota). Tin
  ghim Nổi bật ưu tiên đầu danh sách, hết 7 ngày tự hết.
- **Admin billing:** permission `billing.view` (auditor được cấp sẵn),
  `billing.manage`, `plans.manage`; Super Admin bypass. Trang
  `/admin/billing`: doanh thu mock, đơn nạp, subscription, ví/giao
  dịch, điều chỉnh ví có lý do, hủy/hoàn tiền subscription, sửa
  giá/quota gói — mọi thao tác ghi audit log.
- **Demo local:** khi `SEED_DEMO_DATA=true` ở môi trường
  dev/local/test, candidate/company demo được cộng một lần 500.000đ
  mock vào ví để thử mua Premium; production không tự cấp.
  Trên bản demo công khai, người dùng tự nạp mock tại `/wallet`.

## Chạy test

```bash
cd backend
pytest
```

Test dùng SQLite in-memory nên không cần PostgreSQL đang chạy (79 test).
Frontend kiểm chứng bằng `cd frontend && npm ci && npm run build`.
Cả hai bước này, cộng một job build Docker image, cũng là nội dung của GitHub Actions CI
(`.github/workflows/ci.yml`, trigger push/PR vào `main`, Python 3.12 +
Node 22); CI chỉ chạy sau khi push lên GitHub.

## Cấu trúc thư mục

```text
hirehub/
├── .github/workflows/ # CI: pytest backend + build frontend
├── frontend/          # ReactJS + Vite
│   └── src/
│       ├── api/       # client + hàm gọi API
│       ├── features/  # auth (context)
│       ├── layouts/   # MainLayout
│       ├── pages/     # Home, Jobs, JobDetail, CompanyJobs/Dashboard/Applicants,
│       │              # CandidateApplications, SavedJobs, Login, Register, Profile
│       ├── components/ # JobCard, SaveJobButton, CvManager, ApplicationStatus
│       └── routes/    # ProtectedRoute
├── backend/           # FastAPI
│   ├── app/
│   │   ├── api/       # routes + dependencies (phân quyền)
│   │   ├── core/      # config, security (JWT, hash), rate_limit
│   │   ├── db/        # engine, session, Base
│   │   ├── models/    # SQLAlchemy models
│   │   ├── schemas/   # Pydantic schemas
│   │   └── services/  # business logic
│   ├── alembic/       # migrations
│   └── tests/
└── docker-compose.yml
```

## Trạng thái theo kế hoạch 4 tuần

1. ~~Tuần 1: auth + hồ sơ candidate/company, phân quyền theo role.~~ (đã xong, đã deploy)
2. ~~Tuần 2: jobs/skills, CRUD tin, tìm kiếm/lọc/phân trang, UI danh sách + chi tiết + quản lý tin.~~ (đã xong, đã deploy)
3. ~~Tuần 3: `applications`, `saved_jobs`; upload CV (PDF, giới hạn dung lượng); dashboard công ty + ứng viên.~~ (đã xong gồm snapshot CV theo hồ sơ, chặn nộp sau hạn, state machine trạng thái và validate PDF bằng pypdf; **đã push GitHub commit `7c296c8` và deploy live trên Render**: https://hirehub-98sl.onrender.com)
4. ~~Tuần 4 (polish + hardening): GitHub Actions CI, sơ đồ kiến trúc Mermaid, rate limiting, chặn body quá lớn (413), chống dò ID bằng 404, sửa race condition, GET dashboard không ghi DB, frontend xử lý 429/token hết hạn, trang 404. Đã push (commit `352aced` + CI `2901558`, CI xanh cả 3 job) và deploy live trên Render.~~
5. ~~Responsive + chat WebSocket + admin: giao diện mobile/tablet/desktop, chat gắn với hồ sơ ứng tuyển, màn quản trị `/admin` kèm audit log. Đã push commit `0ab8ce4`, CI xanh và deploy live.~~
6. Notifications (đang ở local, chưa push/deploy): chuông/badge, dropdown + trang thông báo, API/WS realtime, dedupe/gộp chat. Còn lại: ảnh chụp màn hình cho README và push/deploy bản này khi sẵn sàng.

> Lưu ý bảo mật: đổi `SECRET_KEY` và mật khẩu PostgreSQL trong `.env` trước khi deploy. Access token hiện lưu ở `localStorage` cho đơn giản; khi làm refresh token, hãy chuyển sang httpOnly cookie.
>
> Rate limiting login/register là bộ đếm sliding-window trong bộ nhớ tiến trình, khóa theo IP + endpoint, không thêm dependency. Trade-off: bộ đếm reset khi restart/redeploy và không chia sẻ giữa nhiều instance (scale ngang cần Redis hoặc giới hạn ở reverse proxy). Code chỉ dùng `request.client.host`, **không tin header `X-Forwarded-For`** (client tự giả được header này để né giới hạn); sau trusted proxy cần cấu hình uvicorn `--forwarded-allow-ips` thì IP thật mới hiện đúng — trước khi cấu hình, người dùng chung một IP proxy/NAT sẽ dùng chung một ngưỡng, vì vậy ngưỡng mặc định để khá thoáng (login 20 lần/5 phút, register 20 lần/giờ) và chỉnh được qua `LOGIN_RATE_LIMIT_*` / `REGISTER_RATE_LIMIT_*` (đặt attempts = 0 để tắt).

## Deploy demo lên Render (miễn phí)

Repo đã có sẵn `render.yaml` (Blueprint) và `Dockerfile` ở thư mục gốc: frontend
được build rồi phục vụ trực tiếp từ FastAPI, nên cả demo chạy trên **một URL duy
nhất** cùng một PostgreSQL miễn phí của Render.

1. Đẩy code lên GitHub.
2. Tạo tài khoản [Render](https://render.com) (đăng nhập bằng GitHub cho nhanh).
3. Trong Render Dashboard: **New → Blueprint**, chọn repo HireHub, bấm **Apply**.
4. Chờ build xong, mở URL dạng `https://hirehub-xxxx.onrender.com`.

Bản demo hiện tại: https://hirehub-98sl.onrender.com (Swagger tại
https://hirehub-98sl.onrender.com/docs). Đây là bản Tuần 4 + hardening
(commit `352aced`, CI xanh ở `2901558`); responsive, chat WebSocket, admin và
notifications ở local chưa được push/deploy tại thời điểm cập nhật README này.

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

## Gợi ý bullet cho CV

Số liệu dưới đây lấy từ code/test đã chạy thật ở local (79 test backend
pass, 63 REST operation theo OpenAPI + 2 WebSocket endpoint, 8 migration
Alembic `0001`–`0008`):

- "Xây dựng HireHub — nền tảng tuyển dụng fullstack (React, FastAPI, PostgreSQL) với 2 vai trò candidate/company, phân quyền JWT + Argon2, rate limiting cho auth/nộp hồ sơ/upload CV, tìm kiếm/lọc/phân trang việc làm, nộp hồ sơ theo state machine trạng thái, lưu việc và dashboard cho cả hai phía."
- "Thiết kế upload CV PDF (validate cấu trúc thật bằng pypdf, giới hạn 2 MB) lưu trong PostgreSQL do filesystem Render ephemeral, snapshot CV theo từng hồ sơ ứng tuyển để công ty luôn tải đúng bản đã nộp; chống nộp trùng bằng unique constraint ở tầng DB."
- "Thiết kế RBAC cho admin (một Super Admin bypass mọi kiểm tra quyền với partial unique index, admin thường kiểm tra permission theo nhiều role — một role nhiều quyền/một admin nhiều role, thu hồi quyền hiệu lực ngay, chống leo thang quyền và audit mọi thay đổi role)."
- "Thiết kế chat realtime bằng WebSocket gắn với từng hồ sơ ứng tuyển (ticket xác thực một lần không lộ token trong URL, typing/presence/read receipt, reconnect đồng bộ lịch sử, chống trùng bằng client_message_id), màn quản trị admin với audit log/kiểm duyệt có lý do, và notifications bền trong DB đẩy realtime sau commit với dedupe/gộp thông báo chat theo conversation."
- "Thiết kế hệ thống Premium/wallet với ledger bất biến và idempotency chống cộng/trừ tiền hai lần, checkout mock + webhook ký HMAC sẵn sàng thay provider thật, entitlement/quota/boost enforce ở backend và admin billing theo RBAC kèm audit."
- "Viết 87 test backend bằng pytest, đóng gói Docker Compose, deploy demo công khai trên Render kèm seed data/tài khoản demo; GitHub Actions CI chạy pytest + build frontend + Docker build và đã xanh trên GitHub."

## Hướng phát triển

- Chuyển CV sang object storage (S3/Cloudinary) + signed URL (snapshot CV theo từng lần nộp hồ sơ đã làm ở Tuần 3)
- Refresh token trong httpOnly cookie (hiện chỉ có access token ngắn hạn ở `localStorage`)
- Ảnh chụp màn hình trong README; push/deploy bản notifications
- Chat scale ngang: connection manager và ticket đang ở bộ nhớ một instance; nhiều instance cần Redis pub/sub + shared ticket store
- Rate limiting dùng Redis/reverse proxy khi chạy nhiều instance; cấu hình trusted proxy để lấy IP thật sau Render
- PostgreSQL full-text search, email/push thông báo ngoài ứng dụng, gợi ý job theo kỹ năng
