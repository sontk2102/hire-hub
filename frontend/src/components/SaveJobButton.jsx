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
        className={`inline-flex min-h-11 w-full items-center justify-center rounded-lg border border-slate-300 px-3 py-2.5 text-sm font-medium hover:border-indigo-300 hover:text-indigo-600 sm:w-auto ${className}`}
      >
        ♡ Lưu việc
      </Link>
    );
  }
  if (!isCandidate) return null;

  return (
    <span className="flex w-full flex-col items-stretch gap-1 sm:inline-flex sm:w-auto sm:items-start">
    <button
      type="button"
      disabled={
        mutation.isPending || savedIdsQuery.isLoading || savedIdsQuery.isError
      }
      onClick={() => mutation.mutate()}
      aria-pressed={isSaved}
      className={`min-h-11 w-full rounded-lg border px-3 py-2.5 text-sm font-medium disabled:opacity-60 sm:w-auto ${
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
