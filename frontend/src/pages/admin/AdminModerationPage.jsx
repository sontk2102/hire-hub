import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import {
  fetchAdminApplications,
  fetchAdminConversationMessages,
  fetchAdminConversations,
} from "../../api/admin";
import ApplicationStatusBadge, {
  APPLICATION_STATUS_LABELS,
} from "../../components/ApplicationStatus";
import {
  AdminError,
  AdminForbidden,
  AdminLoading,
  AdminPageHeader,
  AdminPagination,
  ConfirmActionDialog,
  formatAdminDate,
} from "../../components/admin/AdminUI";
import { useAuth } from "../../features/auth/AuthContext";

const PAGE_SIZE = 20;

function ApplicationsTab() {
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const query = useQuery({
    queryKey: ["admin-applications", search, status, page],
    queryFn: () =>
      fetchAdminApplications({
        search,
        status,
        page,
        page_size: PAGE_SIZE,
      }),
  });
  const totalPages = query.data
    ? Math.max(1, Math.ceil(query.data.total / PAGE_SIZE))
    : page;
  useEffect(() => {
    // Only clamp once fresh data for this page has arrived; while
    // fetching, data is undefined and totalPages falls back to page.
    if (page > totalPages) setPage(totalPages);
  }, [page, totalPages]);

  return (
    <div>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="text-sm font-medium">
          Tìm theo ứng viên/tin
          <input
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              setPage(1);
            }}
            maxLength={200}
          className="mt-1 min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5"
          />
        </label>
        <label className="text-sm font-medium">
          Trạng thái
          <select
            value={status}
            onChange={(event) => {
              setStatus(event.target.value);
              setPage(1);
            }}
            maxLength={200}
          className="mt-1 min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5"
          >
            <option value="">Tất cả</option>
            {Object.entries(APPLICATION_STATUS_LABELS).map(
              ([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ),
            )}
          </select>
        </label>
      </div>

      {query.isLoading && <AdminLoading />}
      {query.isError && (
        <AdminError
          message="Không tải được danh sách hồ sơ."
          onRetry={() => query.refetch()}
        />
      )}
      {query.isSuccess && query.data.total === 0 && (
        <div className="mt-6 rounded-3xl bg-white p-5 text-center shadow-sm sm:p-8">
          Không có hồ sơ nào khớp bộ lọc.
        </div>
      )}
      {query.isSuccess && query.data.total > 0 && (
        <>
          <div className="mt-6 space-y-3">
            {query.data.items.map((application) => (
              <article
                key={application.id}
                className="min-w-0 rounded-2xl bg-white p-4 shadow-sm sm:p-5"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0 flex-1">
                    <p className="break-words font-semibold">
                      {application.candidate_name}
                    </p>
                    <p className="break-all text-sm text-slate-600">
                      {application.candidate_email}
                    </p>
                    <p className="mt-1 break-words text-sm text-slate-600">
                      {application.job_title} · {application.company_name}
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      Nộp {formatAdminDate(application.created_at)} ·{" "}
                      {application.has_cv ? "Có CV snapshot" : "Không có CV"}{" "}
                      · {application.messages_count} tin nhắn
                    </p>
                  </div>
                  <ApplicationStatusBadge status={application.status} />
                </div>
              </article>
            ))}
          </div>
          <AdminPagination
            page={page}
            totalPages={totalPages}
            onPageChange={setPage}
          />
        </>
      )}
    </div>
  );
}

function ConversationsTab() {
  const { hasPermission } = useAuth();
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [viewTarget, setViewTarget] = useState(null);
  const [viewed, setViewed] = useState(null);
  const [viewError, setViewError] = useState("");
  const [viewPending, setViewPending] = useState(false);

  const query = useQuery({
    queryKey: ["admin-conversations", search, page],
    queryFn: () =>
      fetchAdminConversations({ search, page, page_size: PAGE_SIZE }),
  });
  const totalPages = query.data
    ? Math.max(1, Math.ceil(query.data.total / PAGE_SIZE))
    : page;
  useEffect(() => {
    // Only clamp once fresh data for this page has arrived; while
    // fetching, data is undefined and totalPages falls back to page.
    if (page > totalPages) setPage(totalPages);
  }, [page, totalPages]);

  async function handleView(reason) {
    setViewPending(true);
    setViewError("");
    try {
      const data = await fetchAdminConversationMessages(
        viewTarget.id,
        reason,
        { limit: 100 },
      );
      setViewed({ ...data, reason });
      setViewTarget(null);
    } catch {
      setViewTarget(null);
      setViewError("Không tải được nội dung cuộc trò chuyện.");
    } finally {
      setViewPending(false);
    }
  }

  return (
    <div>
      <p className="rounded-xl bg-amber-50 px-4 py-3 text-sm text-amber-800">
        Mặc định admin chỉ xem thông tin tổng quan (metadata), không xem
        nội dung tin nhắn. Chỉ mở nội dung khi cần xử lý báo cáo/kiểm
        duyệt; mỗi lần xem đều bắt buộc nhập lý do và được ghi vào nhật
        ký quản trị.
      </p>
      {viewError && (
        <p className="mt-4 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">
          {viewError}
        </p>
      )}
      <label className="mt-5 block text-sm font-medium sm:max-w-md">
        Tìm theo tin/ứng viên/công ty
        <input
          value={search}
          onChange={(event) => {
            setSearch(event.target.value);
            setPage(1);
          }}
          maxLength={200}
          className="mt-1 min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5"
        />
      </label>

      {query.isLoading && <AdminLoading />}
      {query.isError && (
        <AdminError
          message="Không tải được danh sách cuộc trò chuyện."
          onRetry={() => query.refetch()}
        />
      )}
      {query.isSuccess && query.data.total === 0 && (
        <div className="mt-6 rounded-3xl bg-white p-5 text-center shadow-sm sm:p-8">
          Chưa có cuộc trò chuyện nào.
        </div>
      )}
      {query.isSuccess && query.data.total > 0 && (
        <>
          <div className="mt-6 space-y-3">
            {query.data.items.map((conversation) => (
              <article
                key={conversation.id}
                className="min-w-0 rounded-2xl bg-white p-4 shadow-sm sm:p-5"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0 flex-1">
                    <p className="break-words font-semibold">
                      {conversation.candidate_name} ↔{" "}
                      {conversation.company_name}
                    </p>
                    <p className="mt-1 break-words text-sm text-slate-600">
                      {conversation.job_title}
                    </p>
                    <p className="mt-1 break-all text-xs text-slate-500">
                      {conversation.candidate_email} ·{" "}
                      {conversation.company_user_email}
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      {conversation.messages_count} tin nhắn ·{" "}
                      {conversation.unread_count} chưa đọc · Hoạt động cuối{" "}
                      {formatAdminDate(
                        conversation.last_message_at ??
                          conversation.created_at,
                      )}
                    </p>
                  </div>
                  <ApplicationStatusBadge
                    status={conversation.application_status}
                  />
                </div>
                <button
                  type="button"
                  disabled={!hasPermission("moderation.view_chat")}
                  title={
                    hasPermission("moderation.view_chat")
                      ? undefined
                      : "Cần quyền moderation.view_chat"
                  }
                  onClick={() => setViewTarget(conversation)}
                  className="mt-3 min-h-11 w-full rounded-lg bg-amber-50 px-4 py-2.5 text-sm font-medium text-amber-800 disabled:opacity-50 sm:w-auto"
                >
                  Xem nội dung để kiểm duyệt
                </button>
              </article>
            ))}
          </div>
          <AdminPagination
            page={page}
            totalPages={totalPages}
            onPageChange={setPage}
          />
        </>
      )}

      {viewed && (
        <div className="mt-6 rounded-3xl bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <h2 className="break-words font-semibold">
              Nội dung kiểm duyệt: {viewed.conversation.candidate_name} ↔{" "}
              {viewed.conversation.company_name}
            </h2>
            <button
              type="button"
              onClick={() => setViewed(null)}
              className="min-h-11 rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium"
            >
              Đóng
            </button>
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Lần xem này đã được ghi vào nhật ký quản trị. Admin không sửa
            được nội dung tin nhắn của người dùng.
          </p>
          {viewed.has_more && (
            <div className="mt-4 text-center">
              <p className="text-xs text-amber-700">
                Đang hiện {viewed.items.length} tin mới nhất; còn tin cũ
                hơn chưa hiển thị.
              </p>
              <button
                type="button"
                disabled={viewPending}
                onClick={async () => {
                  setViewPending(true);
                  try {
                    const older = await fetchAdminConversationMessages(
                      viewed.conversation.id,
                      viewed.reason,
                      { limit: 100, before_id: viewed.next_before_id },
                    );
                    setViewed((current) => ({
                      ...older,
                      reason: current.reason,
                      items: [...older.items, ...current.items],
                    }));
                  } catch {
                    setViewError("Không tải được tin nhắn cũ hơn.");
                  } finally {
                    setViewPending(false);
                  }
                }}
                className="mt-2 min-h-11 rounded-lg border border-slate-300 px-4 py-2 text-sm font-medium disabled:opacity-60"
              >
                Xem tin cũ hơn (ghi audit mỗi lần tải)
              </button>
            </div>
          )}
          <div className="mt-4 space-y-3">
            {viewed.items.map((message) => {
              const fromCandidate =
                message.sender_id === viewed.conversation.candidate_id;
              return (
                <div
                  key={message.id}
                  className={`flex ${fromCandidate ? "justify-start" : "justify-end"}`}
                >
                  <div
                    className={`max-w-[85%] rounded-2xl px-3.5 py-2.5 sm:max-w-[70%] ${
                      fromCandidate
                        ? "bg-slate-100"
                        : "bg-indigo-50"
                    }`}
                  >
                    <p className="text-xs font-medium text-slate-500">
                      {fromCandidate
                        ? viewed.conversation.candidate_name
                        : viewed.conversation.company_name}
                    </p>
                    <p className="whitespace-pre-line break-words text-[15px]">
                      {message.body}
                    </p>
                    <p className="mt-1 text-right text-[11px] text-slate-400">
                      {formatAdminDate(message.created_at)}
                    </p>
                  </div>
                </div>
              );
            })}
            {viewed.items.length === 0 && (
              <p className="py-6 text-center text-sm text-slate-500">
                Cuộc trò chuyện chưa có tin nhắn.
              </p>
            )}
          </div>
        </div>
      )}

      {viewTarget && (
        <ConfirmActionDialog
          title="Xem nội dung tin nhắn để kiểm duyệt?"
          description={`Bạn sắp xem nội dung riêng tư giữa ${viewTarget.candidate_name} và ${viewTarget.company_name}. Hành động này sẽ được ghi vào nhật ký quản trị kèm lý do.`}
          confirmLabel="Xem nội dung"
          requireReason
          pending={viewPending}
          onCancel={() => setViewTarget(null)}
          onConfirm={handleView}
        />
      )}
    </div>
  );
}

export default function AdminModerationPage() {
  const { hasPermission } = useAuth();
  const [tab, setTab] = useState("applications");
  if (!hasPermission("moderation.view")) {
    return (
      <section>
        <AdminPageHeader
          title="Hồ sơ & chat"
          description="Giám sát hồ sơ ứng tuyển và cuộc trò chuyện ở mức tổng quan."
        />
        <AdminForbidden permission="moderation.view" />
      </section>
    );
  }
  return (
    <section>
      <AdminPageHeader
        title="Hồ sơ & chat"
        description="Giám sát hồ sơ ứng tuyển và cuộc trò chuyện ở mức tổng quan."
      />
      <div
        className="mt-6 flex flex-wrap gap-2"
        role="tablist"
        aria-label="Loại dữ liệu giám sát"
      >
        {[
          ["applications", "Hồ sơ ứng tuyển"],
          ["conversations", "Cuộc trò chuyện"],
        ].map(([value, label]) => (
          <button
            key={value}
            type="button"
            role="tab"
            aria-selected={tab === value}
            onClick={() => setTab(value)}
            className={`min-h-11 rounded-lg px-4 py-2.5 text-sm font-medium ${
              tab === value
                ? "bg-indigo-600 text-white"
                : "bg-white text-slate-700 shadow-sm"
            }`}
          >
            {label}
          </button>
        ))}
      </div>
      <div className="mt-6">
        {tab === "applications" ? <ApplicationsTab /> : <ConversationsTab />}
      </div>
    </section>
  );
}
