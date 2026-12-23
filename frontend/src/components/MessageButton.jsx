import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { openConversation } from "../api/chat";

/** Opens (creating if needed) the chat bound to one application. */
export default function MessageButton({ applicationId, className = "" }) {
  const navigate = useNavigate();
  const [pending, setPending] = useState(false);
  const [failed, setFailed] = useState(false);

  async function handleClick() {
    setPending(true);
    setFailed(false);
    try {
      const conversation = await openConversation(applicationId);
      navigate(`/messages/${conversation.id}`);
    } catch {
      setFailed(true);
    } finally {
      setPending(false);
    }
  }

  return (
    <span className="inline-flex flex-col items-stretch gap-1">
      <button
        type="button"
        disabled={pending}
        onClick={handleClick}
        className={`inline-flex min-h-11 items-center justify-center rounded-lg bg-indigo-600 px-3 py-2.5 text-sm font-medium text-white disabled:opacity-60 ${className}`}
      >
        {pending ? "Đang mở…" : "Nhắn tin"}
      </button>
      {failed && (
        <span className="text-xs text-red-600">
          Không mở được cuộc trò chuyện, thử lại nhé.
        </span>
      )}
    </span>
  );
}
