import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { fetchProfile, updateProfile } from "../api/profile";
import CvManager from "../components/CvManager";
import { useAuth } from "../features/auth/AuthContext";

const FIELDS = {
  candidate: [
    { name: "headline", label: "Tiêu đề nghề nghiệp", placeholder: "Fullstack Developer" },
    { name: "skills", label: "Kỹ năng (cách nhau dấu phẩy, dùng tính điểm phù hợp Premium)", placeholder: "React, Python, PostgreSQL" },
    { name: "location", label: "Địa điểm", placeholder: "TP. Hồ Chí Minh" },
    { name: "resume_url", label: "Link CV online (tùy chọn)", placeholder: "https://..." },
    { name: "bio", label: "Giới thiệu", textarea: true },
  ],
  company: [
    { name: "name", label: "Tên công ty" },
    { name: "location", label: "Địa điểm", placeholder: "TP. Hồ Chí Minh" },
    { name: "website", label: "Website", placeholder: "https://..." },
    { name: "logo_url", label: "Link logo", placeholder: "https://..." },
    { name: "description", label: "Giới thiệu công ty", textarea: true },
  ],
};

export default function ProfilePage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [saved, setSaved] = useState(false);
  const fields = FIELDS[user.role];

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["profile", user.role],
    queryFn: () => fetchProfile(user.role),
  });

  const { register, handleSubmit, reset, formState } = useForm();

  useEffect(() => {
    if (data) {
      reset(
        Object.fromEntries(
          fields.map((field) => [
            field.name,
            field.name === "skills"
              ? (data.skills ?? []).join(", ")
              : (data[field.name] ?? ""),
          ]),
        ),
      );
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data, reset]);

  const mutation = useMutation({
    mutationFn: (values) =>
      updateProfile(
        user.role,
        Object.fromEntries(
          Object.entries(values).map(([key, value]) => [
            key,
            key === "skills"
              ? value.split(",").map((v) => v.trim()).filter(Boolean)
              : value.trim() || null,
          ]),
        ),
      ),
    onSuccess: () => {
      setSaved(true);
      queryClient.invalidateQueries({ queryKey: ["profile", user.role] });
    },
  });

  if (isLoading) return <p>Đang tải hồ sơ...</p>;
  if (isError) {
    return (
      <p className="text-red-600">
        Không tải được hồ sơ.{" "}
        <button type="button" className="font-medium underline" onClick={() => refetch()}>
          Thử lại
        </button>
      </p>
    );
  }

  return (
    <div className="space-y-6">
    <form
      onSubmit={handleSubmit((values) => {
        setSaved(false);
        mutation.mutate(values);
      })}
      className="mx-auto max-w-2xl rounded-3xl bg-white p-5 shadow-sm sm:p-8"
    >
      <h1 className="text-2xl font-bold">
        {user.role === "company" ? "Hồ sơ công ty" : "Hồ sơ ứng viên"}
      </h1>
      <p className="mt-1 break-all text-sm text-slate-500">
        {user.full_name} · {user.email}
        {data?.is_premium && (
          <span className="ml-2 rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-bold text-amber-800">
            PREMIUM
          </span>
        )}
      </p>

      {fields.map((field) => (
        <div key={field.name} className="mt-5">
          <label className="block text-sm font-medium">{field.label}</label>
          {field.textarea ? (
            <textarea
              rows={4}
              className="mt-1 min-h-11 w-full rounded-lg border px-3 py-2.5"
              maxLength={5000}
              {...register(field.name)}
            />
          ) : (
            <input
              placeholder={field.placeholder}
              maxLength={field.name.endsWith("_url") || field.name === "website" ? 2048 : 255}
              className="mt-1 min-h-11 w-full rounded-lg border px-3 py-2.5"
              {...register(field.name, {
                // Company name is NOT NULL in the DB; blank must be a
                // field error here, not a generic save failure.
                required:
                  field.name === "name" ? "Tên công ty không được để trống" : false,
                validate: (value) =>
                  field.name !== "name" ||
                  value.trim().length > 0 ||
                  "Tên công ty không được để trống",
              })}
            />
          )}
          {formState.errors[field.name] && (
            <p className="mt-1 text-sm text-red-600">
              {formState.errors[field.name].message}
            </p>
          )}
        </div>
      ))}

      {mutation.isError && (
        <p className="mt-4 text-sm text-red-600">Lưu thất bại, hãy thử lại.</p>
      )}
      {saved && <p className="mt-4 text-sm text-green-600">Đã lưu hồ sơ.</p>}

      <button
        disabled={formState.isSubmitting || mutation.isPending}
        className="mt-6 w-full rounded-lg bg-indigo-600 px-5 py-3 font-medium text-white disabled:opacity-60 sm:w-auto"
      >
        {mutation.isPending ? "Đang lưu..." : "Lưu hồ sơ"}
      </button>
    </form>
    {user.role === "candidate" && (
      <div className="mx-auto max-w-2xl">
        <CvManager />
      </div>
    )}
    </div>
  );
}
