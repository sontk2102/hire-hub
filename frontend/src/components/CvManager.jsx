import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  apiErrorMessage,
  deleteCv,
  downloadOwnCv,
  fetchCvMetadata,
  uploadCv,
} from "../api/applications";
import { formatDate } from "./JobCard";

const MAX_CV_BYTES = 2 * 1024 * 1024;

function formatSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1).replace(".", ",")} MB`;
}

/** Upload/replace/download/delete the candidate's PDF CV (max 2 MB). */
export default function CvManager({ compact = false }) {
  const queryClient = useQueryClient();
  const [errorMessage, setErrorMessage] = useState("");
  const [notice, setNotice] = useState("");

  const cvQuery = useQuery({
    queryKey: ["candidate-cv"],
    queryFn: fetchCvMetadata,
    retry: false,
  });
  const hasCv = cvQuery.isSuccess;
  const noCv = cvQuery.isError && cvQuery.error?.response?.status === 404;

  function invalidate() {
    queryClient.invalidateQueries({ queryKey: ["candidate-cv"] });
    queryClient.invalidateQueries({ queryKey: ["candidate-dashboard"] });
    queryClient.invalidateQueries({ queryKey: ["my-applications"] });
  }

  const uploadMutation = useMutation({
    mutationFn: uploadCv,
    onSuccess: () => {
      setErrorMessage("");
      setNotice("Đã tải CV lên thành công.");
      invalidate();
    },
    onError: (error) =>
      setErrorMessage(
        apiErrorMessage(
          error,
          "Tải CV thất bại. Chỉ nhận file PDF tối đa 2 MB.",
        ),
      ),
  });

  const deleteMutation = useMutation({
    mutationFn: deleteCv,
    onSuccess: () => {
      setErrorMessage("");
      setNotice("Đã xóa CV.");
      invalidate();
    },
    onError: () => setErrorMessage("Xóa CV thất bại, hãy thử lại."),
  });

  function handleFileChange(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setNotice("");
    if (file.type !== "application/pdf" && !file.name.toLowerCase().endsWith(".pdf")) {
      setErrorMessage("Chỉ nhận file CV định dạng PDF.");
      return;
    }
    if (file.size > MAX_CV_BYTES) {
      setErrorMessage("CV tối đa 2 MB, hãy chọn file nhỏ hơn.");
      return;
    }
    uploadMutation.mutate(file);
  }

  return (
    <div
      className={
        compact
          ? "rounded-2xl border border-slate-200 bg-slate-50 p-4"
          : "rounded-3xl bg-white p-5 shadow-sm sm:p-8"
      }
    >
      <h2 className={compact ? "font-semibold" : "text-2xl font-bold"}>
        CV của bạn (PDF, tối đa 2 MB)
      </h2>

      {cvQuery.isLoading && (
        <p className="mt-3 text-sm text-slate-500">Đang kiểm tra CV...</p>
      )}
      {cvQuery.isError && !noCv && (
        <p className="mt-3 text-sm text-red-600">
          Không kiểm tra được CV.{" "}
          <button
            type="button"
            onClick={() => cvQuery.refetch()}
            className="font-medium underline"
          >
            Thử lại
          </button>
        </p>
      )}
      {noCv && (
        <p className="mt-3 text-sm text-amber-700">
          Bạn chưa tải CV lên. Hãy tải CV PDF để nhà tuyển dụng xem được hồ
          sơ của bạn khi bạn nộp đơn.
        </p>
      )}
      {hasCv && (
        <p className="mt-3 text-sm text-slate-600">
          <span className="break-all font-medium text-slate-900">
            {cvQuery.data.filename}
          </span>{" "}
          · {formatSize(cvQuery.data.size_bytes)} · tải lên{" "}
          {formatDate(cvQuery.data.uploaded_at)}
        </p>
      )}

      {notice && <p className="mt-3 text-sm text-emerald-700">{notice}</p>}
      {errorMessage && (
        <p className="mt-3 text-sm text-red-600">{errorMessage}</p>
      )}

      <div className="mt-4 flex flex-col gap-2 text-sm min-[420px]:flex-row min-[420px]:flex-wrap">
        <label className="inline-flex min-h-11 cursor-pointer items-center justify-center rounded-lg bg-indigo-600 px-4 py-2.5 text-center font-medium text-white">
          {uploadMutation.isPending
            ? "Đang tải lên..."
            : hasCv
              ? "Thay CV khác"
              : "Tải CV lên"}
          <input
            type="file"
            accept="application/pdf,.pdf"
            className="hidden"
            disabled={uploadMutation.isPending}
            onChange={handleFileChange}
          />
        </label>
        {hasCv && (
          <>
            <button
              type="button"
              onClick={() =>
                downloadOwnCv(cvQuery.data.filename).catch(() =>
                  setErrorMessage("Không tải được CV, hãy thử lại."),
                )
              }
              className="min-h-11 rounded-lg border border-slate-300 bg-white px-4 py-2.5 font-medium"
            >
              Tải CV xuống
            </button>
            <button
              type="button"
              disabled={deleteMutation.isPending}
              onClick={() => {
                if (window.confirm("Xóa CV hiện tại? CV đã đính kèm các hồ sơ đã nộp sẽ không bị ảnh hưởng.")) {
                  deleteMutation.mutate();
                }
              }}
              className="min-h-11 rounded-lg bg-red-50 px-4 py-2.5 font-medium text-red-700 disabled:opacity-60"
            >
              Xóa CV
            </button>
          </>
        )}
      </div>
    </div>
  );
}
