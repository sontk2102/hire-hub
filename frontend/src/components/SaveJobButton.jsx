import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { fetchSavedJobIds, saveJob, unsaveJob } from "../api/applications";
import { useAuth } from "../features/auth/AuthContext";

export default function SaveJobButton({ jobId, className = "" }) {
  const { user } = useAuth();
  const [errorMessage, setErrorMessage] = useState("");
  const queryClient = useQueryClient();
  const isCandidate = user?.role === "candidate";

  const savedIdsQuery = useQuery({
    queryKey: ["saved-job-ids"],
    queryFn: fetchSavedJobIds,
    enabled: isCandidate,
  });
  const isSaved = savedIdsQuery.data?.includes(jobId) ?? false;

  const mutation = useMutation({
    mutationFn: () => (isSaved ? unsaveJob(jobId) : saveJob(jobId)),
    onSuccess: () => {
      setErrorMessage("");
      queryClient.invalidateQueries({ queryKey: ["saved-job-ids"] });
      queryClient.invalidateQueries({ queryKey: ["saved-jobs"] });
      queryClient.invalidateQueries({ queryKey: ["candidate-dashboard"] });
    },
    onMutate: () => setErrorMessage(""),
    onError: () =>
      setErrorMessage(
        isSaved
          ? "Không bỏ lưu được việc, hãy thử lại."
          : "Không lưu được việc, hãy thử lại.",
      ),
  });

  if (!user) {
    return (
      <Link
        to="/login"
        className={`rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium hover:border-indigo-300 hover:text-indigo-600 ${className}`}
      >
        ♡ Lưu việc
      </Link>
    );
  }
  if (!isCandidate) return null;

  return (
    <span className="inline-flex flex-col items-start gap-1">
    <button
      type="button"
      disabled={
        mutation.isPending || savedIdsQuery.isLoading || savedIdsQuery.isError
      }
      onClick={() => mutation.mutate()}
      aria-pressed={isSaved}
      className={`rounded-lg border px-3 py-2 text-sm font-medium disabled:opacity-60 ${
        isSaved
          ? "border-indigo-300 bg-indigo-50 text-indigo-700"
          : "border-slate-300 hover:border-indigo-300 hover:text-indigo-600"
      } ${className}`}
    >
      {mutation.isPending
        ? "Đang xử lý..."
        : isSaved
          ? "♥ Đã lưu"
          : "♡ Lưu việc"}
    </button>
    {savedIdsQuery.isError && (
      <span role="alert" className="text-xs text-red-600">
        Không kiểm tra được trạng thái lưu việc.{" "}
        <button
          type="button"
          className="font-medium underline"
          onClick={() => savedIdsQuery.refetch()}
        >
          Thử lại
        </button>
      </span>
    )}
    {errorMessage && (
      <span role="alert" className="text-xs text-red-600">
        {errorMessage}
      </span>
    )}
    </span>
  );
}
