// Vietnamese relative time ("5 phút trước") with an absolute
// timestamp available for the title attribute.
export function formatRelativeTime(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  const diffSeconds = Math.floor((Date.now() - date.getTime()) / 1000);
  if (diffSeconds < 45) return "Vừa xong";
  const minutes = Math.floor(diffSeconds / 60);
  if (minutes < 60) return `${minutes} phút trước`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} giờ trước`;
  const days = Math.floor(hours / 24);
  if (days < 7) return `${days} ngày trước`;
  const weeks = Math.floor(days / 7);
  if (weeks < 5) return `${weeks} tuần trước`;
  const months = Math.floor(days / 30);
  if (months < 12) return `${Math.max(1, months)} tháng trước`;
  return `${Math.floor(days / 365)} năm trước`;
}

export function formatAbsoluteTime(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleString("vi-VN", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

// Notification links come from the server; only ever navigate to an
// internal path. "//evil.example" starts with "/" but is
// protocol-relative, so reject it (and backslash variants) too.
export function safeInternalPath(link) {
  if (typeof link !== "string") return null;
  if (!link.startsWith("/")) return null;
  if (link.startsWith("//") || link.startsWith("/\\")) return null;
  if (/[\s\\]/.test(link)) return null;
  return link;
}
