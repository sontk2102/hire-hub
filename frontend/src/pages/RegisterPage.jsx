import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link, useNavigate } from "react-router-dom";
import { z } from "zod";
import { register as registerRequest } from "../api/auth";

const schema = z.object({
  full_name: z.string().trim().min(1, "Hãy nhập họ tên").max(255),
  email: z.string().email("Email không hợp lệ"),
  password: z.string().min(8, "Mật khẩu cần ít nhất 8 ký tự"),
  role: z.enum(["candidate", "company"]),
});

export default function RegisterPage() {
  const navigate = useNavigate();
  const [serverError, setServerError] = useState("");
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm({
    resolver: zodResolver(schema),
    defaultValues: { role: "candidate" },
  });

  async function onSubmit(values) {
    setServerError("");
    try {
      await registerRequest(values);
      navigate("/login");
    } catch (error) {
      const status = error.response?.status;
      if (status === 409) {
        setServerError("Email này đã được đăng ký.");
      } else if (status === 429) {
        const retryAfter = error.response?.headers?.["retry-after"];
        setServerError(
          retryAfter
            ? `Quá nhiều lần đăng ký, hãy thử lại sau ${retryAfter} giây.`
            : "Quá nhiều lần đăng ký, hãy thử lại sau ít phút.",
        );
      } else {
        setServerError("Đăng ký thất bại, hãy thử lại.");
      }
    }
  }

  return (
    <form
      onSubmit={handleSubmit(onSubmit)}
      className="mx-auto max-w-md rounded-3xl bg-white p-5 shadow-sm sm:p-8"
    >
      <h1 className="text-2xl font-bold">Đăng ký</h1>

      <label className="mt-6 block text-sm font-medium">Họ tên</label>
      <input className="mt-1 min-h-11 w-full rounded-lg border px-3 py-2.5" {...register("full_name")} />
      {errors.full_name && (
        <p className="mt-1 text-sm text-red-600">{errors.full_name.message}</p>
      )}

      <label className="mt-4 block text-sm font-medium">Email</label>
      <input
        type="email"
        className="mt-1 min-h-11 w-full rounded-lg border px-3 py-2.5"
        {...register("email")}
      />
      {errors.email && <p className="mt-1 text-sm text-red-600">{errors.email.message}</p>}

      <label className="mt-4 block text-sm font-medium">Mật khẩu</label>
      <input
        type="password"
        className="mt-1 min-h-11 w-full rounded-lg border px-3 py-2.5"
        {...register("password")}
      />
      {errors.password && (
        <p className="mt-1 text-sm text-red-600">{errors.password.message}</p>
      )}

      <label className="mt-4 block text-sm font-medium">Bạn là</label>
      <select className="mt-1 min-h-11 w-full rounded-lg border px-3 py-2.5" {...register("role")}>
        <option value="candidate">Ứng viên tìm việc</option>
        <option value="company">Công ty tuyển dụng</option>
      </select>

      {serverError && <p className="mt-4 text-sm text-red-600">{serverError}</p>}

      <button
        disabled={isSubmitting}
        className="mt-6 w-full rounded-lg bg-indigo-600 px-4 py-3 font-medium text-white disabled:opacity-60"
      >
        {isSubmitting ? "Đang đăng ký..." : "Đăng ký"}
      </button>
      <p className="mt-4 text-center text-sm text-slate-600">
        Đã có tài khoản?{" "}
        <Link to="/login" className="font-medium text-indigo-600">
          Đăng nhập
        </Link>
      </p>
    </form>
  );
}
