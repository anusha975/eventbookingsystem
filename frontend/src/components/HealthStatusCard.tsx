import type { DatabaseStatus, HealthResponse, ServiceStatus } from "../types/health";

interface HealthStatusCardProps {
  health: HealthResponse | null;
  loading: boolean;
  error: string | null;
  onRefresh: () => void;
}

const SERVICE_BADGE_STYLES: Record<ServiceStatus, string> = {
  ok: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  degraded: "bg-amber-500/15 text-amber-300 border-amber-500/30",
};

const DATABASE_TEXT_STYLES: Record<DatabaseStatus, string> = {
  connected: "text-emerald-400",
  not_configured: "text-amber-300",
  disconnected: "text-rose-400",
};

export function HealthStatusCard({
  health,
  loading,
  error,
  onRefresh,
}: HealthStatusCardProps) {
  return (
    <div className="mt-6 rounded-xl border border-slate-800 bg-slate-950/60 p-5">
      <div className="flex items-center justify-between gap-4 border-b border-slate-800/80 pb-3">
        <h2 className="text-sm font-semibold text-slate-200">System Health</h2>
        <button
          type="button"
          onClick={onRefresh}
          disabled={loading}
          className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-200 transition hover:border-indigo-500 hover:text-white disabled:cursor-not-allowed disabled:opacity-50"
        >
          {loading ? "Checking..." : "Refresh"}
        </button>
      </div>

      <div className="mt-4">
        {loading && !health && (
          <p className="text-sm text-slate-400">Checking backend status...</p>
        )}

        {error && (
          <div
            role="alert"
            className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-sm text-rose-300"
          >
            {error}
          </div>
        )}

        {health && !error && (
          <dl className="grid grid-cols-2 gap-4 text-sm">
            <div>
              <dt className="text-slate-400">Service</dt>
              <dd className="mt-0.5 font-medium text-slate-100">{health.service}</dd>
            </div>
            <div>
              <dt className="text-slate-400">Status</dt>
              <dd className="mt-0.5">
                <span
                  className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${SERVICE_BADGE_STYLES[health.status]}`}
                >
                  {health.status}
                </span>
              </dd>
            </div>
            <div>
              <dt className="text-slate-400">Database</dt>
              <dd className={`mt-0.5 font-medium ${DATABASE_TEXT_STYLES[health.database]}`}>
                {health.database}
              </dd>
            </div>
            <div>
              <dt className="text-slate-400">Version</dt>
              <dd className="mt-0.5 font-medium text-slate-100">
                {health.version} ({health.environment})
              </dd>
            </div>
          </dl>
        )}
      </div>
    </div>
  );
}
