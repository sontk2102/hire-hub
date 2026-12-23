import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { z } from "zod";
import { useAuth } from "../features/auth/AuthContext";

const schema = z.object({
  email: z.string().email("Email không hợp lệ"),
  password: z.string().min(1, "Hãy nhập mật khẩu"),
});

export default function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [serverError, setServerError] = useState("");
  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm({ resolver: zodResolver(schema) });

  // Public demo accounts, seeded when SEED_DEMO_DATA=true (Render demo).
  function fillDemo(email) {
    setValue("email", email);
    setValue("password", "Demo1234!");
  }

  async function onSubmit({ email, password }) {
    setServerError("");
    try {
      const currentUser = await login(email, password);
      navigate(
        location.state?.from?.pathname ??
          (currentUser.role === "admin" ? "/admin" : "/"),
        { replace: true },
      );
    } catch (error) {
      const status = error?.response?.status;
      if (status === 429) {
        const retryAfter = error?.response?.headers?.["retry-after"];
        setServerError(
          retryAfter
            ? `Quá nhiều lần thử đăng nhập, hãy thử lại sau ${retryAfter} giây.`
            : "Quá nhiều lần thử đăng nhập, hãy thử lại sau ít phút.",
        );
      } else if (status === 401) {
        setServerError("Email hoặc mật khẩu không đúng.");
      } else {
        setServerError("Không kết nối được tới máy chủ, hãy thử lại.");
      }
    }
  }

  return (
    <form
      onSubmit={handleSubmit(onSubmit)}
      className="mx-auto max-w-md rounded-3xl bg-white p-5 shadow-sm sm:p-8"
    >
      <h1 className="text-2xl font-bold">Đăng nhập</h1>
      <label className="mt-6 block text-sm font-medium">Email</label>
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

      {serverError && <p className="mt-4 text-sm text-red-600">{serverError}</p>}

      <button
        disabled={isSubmitting}
        className="mt-6 w-full rounded-lg bg-indigo-600 px-4 py-3 font-medium text-white disabled:opacity-60"
      >
        {isSubmitting ? "Đang đăng nhập..." : "Đăng nhập"}
      </button>
      <div className="mt-4 rounded-xl bg-slate-50 p-3 text-center text-sm text-slate-600">
        <p className="font-medium text-slate-700">Tài khoản demo (bấm để điền sẵn)</p>
        <div className="mt-2 flex flex-col justify-center gap-2 min-[420px]:flex-row">
          <button
            type="button"
            onClick={() => fillDemo("candidate@hirehub.demo")}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2.5 font-medium text-indigo-600 hover:bg-indigo-50"
          >
            Ứng viên demo
          </button>
          <button
            type="button"
            onClick={() => fillDemo("company@hirehub.demo")}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2.5 font-medium text-indigo-600 hover:bg-indigo-50"
          >
            Công ty demo
          </button>
        </div>
        <p className="mt-2 text-xs">Mật khẩu chung: Demo1234!</p>
      </div>
      <p className="mt-4 text-center text-sm text-slate-600">
        Chưa có tài khoản?{" "}
        <Link to="/register" className="font-medium text-indigo-600">
          Đăng ký
        </Link>
      </p>
    </form>
  );
}
