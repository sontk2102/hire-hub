import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  createJob,
  fetchCompanyJob,
  fetchSkills,
  updateJob,
} from "../api/jobs";
import {
  EXPERIENCE_LABELS,
  JOB_STATUS_LABELS,
  JOB_TYPE_LABELS,
} from "../components/JobCard";

const EMPTY_FORM = {
  title: "",
  description: "",
  location: "",
  job_type: "full_time",
  experience_level: "mid",
  salary_min: "",
  salary_max: "",
  status: "draft",
  application_deadline: "",
  skills: "",
};

const inputClass =
  "mt-1 min-h-11 w-full rounded-lg border border-slate-300 px-3 py-2.5";

function errorDetail(error) {
  const detail = error?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    return detail.map((item) => item.msg).join("; ");
  }
  return "Lưu tin thất bại, hãy kiểm tra lại thông tin rồi thử lại.";
}

export default function CompanyJobFormPage() {
  const { id } = useParams();
  const isEditing = Boolean(id);
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [form, setForm] = useState(EMPTY_FORM);
  const [formError, setFormError] = useState("");

  const jobQuery = useQuery({
    queryKey: ["company-job", id],
    queryFn: () => fetchCompanyJob(id),
    enabled: isEditing,
  });

  const skillsQuery = useQuery({
    queryKey: ["skills"],
    queryFn: fetchSkills,
  });

  useEffect(() => {
    if (jobQuery.data) {
      const job = jobQuery.data;
      setForm({
        title: job.title,
        description: job.description,
        location: job.location,
        job_type: job.job_type,
        experience_level: job.experience_level,
        salary_min: job.salary_min ?? "",
        salary_max: job.salary_max ?? "",
        status: job.status,
        application_deadline: job.application_deadline ?? "",
        skills: job.skills.map((skill) => skill.name).join(", "),
      });
    }
  }, [jobQuery.data]);

  const mutation = useMutation({
    mutationFn: (payload) =>
      isEditing ? updateJob(id, payload) : createJob(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["company-jobs"] });
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
      queryClient.invalidateQueries({ queryKey: ["latest-jobs"] });
      navigate("/company/jobs", {
        state: {
          message: isEditing
            ? "Đã cập nhật tin tuyển dụng."
            : "Đã tạo tin tuyển dụng.",
        },
      });
    },
    onError: (error) => setFormError(errorDetail(error)),
  });

  function update(field, value) {
    setForm((current) => ({ ...current, [field]: value }));
  }

  function handleSubmit(event) {
    event.preventDefault();
    setFormError("");

    const salaryMin = form.salary_min === "" ? null : Number(form.salary_min);
    const salaryMax = form.salary_max === "" ? null : Number(form.salary_max);
    if (
      (salaryMin !== null && (!Number.isInteger(salaryMin) || salaryMin < 0)) ||
      (salaryMax !== null && (!Number.isInteger(salaryMax) || salaryMax < 0))
    ) {
      setFormError("Mức lương phải là số nguyên không âm (VND/tháng).");
      return;
    }
    if (salaryMin !== null && salaryMax !== null && salaryMin > salaryMax) {
      setFormError("Lương tối thiểu không được lớn hơn lương tối đa.");
      return;
    }

    mutation.mutate({
      title: form.title.trim(),
      description: form.description.trim(),
      location: form.location.trim(),
      job_type: form.job_type,
      experience_level: form.experience_level,
      salary_min: salaryMin,
      salary_max: salaryMax,
      status: form.status,
      application_deadline: form.application_deadline || null,
      skills: form.skills
        .split(",")
        .map((skill) => skill.trim())
        .filter(Boolean),
    });
  }

  if (isEditing && jobQuery.isLoading) {
    return <div className="h-64 animate-pulse rounded-3xl bg-slate-200" />;
  }

  if (isEditing && jobQuery.isError) {
    return (
      <section className="rounded-3xl bg-white p-5 text-center shadow-sm sm:p-8">
        <h1 className="text-2xl font-bold">Không tải được tin tuyển dụng</h1>
        <p className="mt-2 text-slate-600">
          Tin có thể không tồn tại hoặc không thuộc công ty của bạn.
        </p>
        <Link
          to="/company/jobs"
          className="mt-5 inline-block rounded-lg bg-indigo-600 px-5 py-3 font-medium text-white"
        >
          ← Về danh sách tin của tôi
        </Link>
      </section>
    );
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="mx-auto max-w-3xl rounded-3xl bg-white p-5 shadow-sm sm:p-8"
    >
      <Link to="/company/jobs" className="text-sm font-medium text-indigo-600">
        ← Tin của tôi
      </Link>
      <h1 className="mt-3 text-2xl font-bold">
        {isEditing ? "Sửa tin tuyển dụng" : "Đăng tin tuyển dụng"}
      </h1>
      <p className="mt-1 text-sm text-slate-500">
        Lưu nháp để hoàn thiện sau, hoặc chọn “Đang tuyển” để hiển thị công
        khai ngay.
      </p>

      <div className="mt-6 grid gap-5 md:grid-cols-2">
        <label className="text-sm font-medium md:col-span-2">
          Tiêu đề *
          <input
            required
            maxLength={255}
            className={inputClass}
            placeholder="Fullstack Developer (ReactJS + FastAPI)"
            value={form.title}
            onChange={(e) => update("title", e.target.value)}
          />
        </label>

        <label className="text-sm font-medium">
          Địa điểm *
          <input
            required
            maxLength={255}
            className={inputClass}
            placeholder="TP. Hồ Chí Minh / Remote"
            value={form.location}
            onChange={(e) => update("location", e.target.value)}
          />
        </label>

        <label className="text-sm font-medium">
          Trạng thái
          <select
            className={inputClass}
            value={form.status}
            onChange={(e) => update("status", e.target.value)}
          >
            {Object.entries(JOB_STATUS_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>

        <label className="text-sm font-medium">
          Loại hình
          <select
            className={inputClass}
            value={form.job_type}
            onChange={(e) => update("job_type", e.target.value)}
          >
            {Object.entries(JOB_TYPE_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>

        <label className="text-sm font-medium">
          Kinh nghiệm
          <select
            className={inputClass}
            value={form.experience_level}
            onChange={(e) => update("experience_level", e.target.value)}
          >
            {Object.entries(EXPERIENCE_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>

        <label className="text-sm font-medium">
          Lương tối thiểu (VND/tháng)
          <input
            type="number"
            min="0"
            step="1000000"
            className={inputClass}
            placeholder="25000000"
            value={form.salary_min}
            onChange={(e) => update("salary_min", e.target.value)}
          />
        </label>

        <label className="text-sm font-medium">
          Lương tối đa (VND/tháng)
          <input
            type="number"
            min="0"
            step="1000000"
            className={inputClass}
            placeholder="40000000"
            value={form.salary_max}
            onChange={(e) => update("salary_max", e.target.value)}
          />
        </label>

        <label className="text-sm font-medium">
          Hạn nộp hồ sơ
          <input
            type="date"
            className={inputClass}
            value={form.application_deadline}
            onChange={(e) => update("application_deadline", e.target.value)}
          />
        </label>

        <label className="text-sm font-medium">
          Kỹ năng (cách nhau bằng dấu phẩy)
          <input
            className={inputClass}
            placeholder="React, FastAPI, PostgreSQL"
            list="skill-suggestions"
            value={form.skills}
            onChange={(e) => update("skills", e.target.value)}
          />
          <datalist id="skill-suggestions">
            {(skillsQuery.data ?? []).map((skill) => (
              <option key={skill.id} value={skill.name} />
            ))}
          </datalist>
        </label>

        <label className="text-sm font-medium md:col-span-2">
          Mô tả công việc *
          <textarea
            required
            rows={8}
            className={inputClass}
            placeholder="Mô tả trách nhiệm, yêu cầu và quyền lợi..."
            value={form.description}
            onChange={(e) => update("description", e.target.value)}
          />
        </label>
      </div>

      {formError && (
        <p className="mt-5 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">
          {formError}
        </p>
      )}

      <div className="mt-6 flex flex-col gap-3 min-[420px]:flex-row min-[420px]:flex-wrap">
        <button
          disabled={mutation.isPending}
          className="w-full rounded-lg bg-indigo-600 px-6 py-3 font-medium text-white disabled:opacity-60 min-[420px]:w-auto"
        >
          {mutation.isPending
            ? "Đang lưu..."
            : isEditing
              ? "Lưu thay đổi"
              : "Tạo tin"}
        </button>
        <Link
          to="/company/jobs"
          className="w-full rounded-lg border border-slate-300 px-6 py-3 text-center font-medium min-[420px]:w-auto"
        >
          Hủy
        </Link>
      </div>
    </form>
  );
}
