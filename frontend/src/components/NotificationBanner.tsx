export interface NotificationState {
  type: "success" | "error";
  message: string;
}

interface NotificationBannerProps {
  notification: NotificationState;
  onDismiss: () => void;
}

export function NotificationBanner({ notification, onDismiss }: NotificationBannerProps) {
  const isSuccess = notification.type === "success";

  return (
    <div
      role={isSuccess ? "status" : "alert"}
      aria-live="polite"
      className={`flex items-center justify-between gap-4 rounded-xl border px-4 py-3 text-sm ${
        isSuccess
          ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-200"
          : "border-rose-500/30 bg-rose-500/10 text-rose-200"
      }`}
    >
      <span>{notification.message}</span>
      <button
        type="button"
        onClick={onDismiss}
        aria-label="Dismiss notification"
        className="rounded-lg px-2 py-0.5 text-xs font-semibold opacity-80 hover:opacity-100"
      >
        Dismiss
      </button>
    </div>
  );
}
