import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { fetchHealthStatus } from "../services/health";
import type { HealthResponse } from "../types/health";

export function Footer() {
  const [health, setHealth] = useState<HealthResponse | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchHealthStatus(controller.signal)
      .then(setHealth)
      .catch(() => setHealth(null));
    return () => controller.abort();
  }, []);

  return (
    <footer className="border-t border-slate-800/80 bg-slate-950/90">
      <div className="mx-auto flex max-w-6xl flex-col gap-4 px-4 py-6 text-xs text-slate-400 sm:flex-row sm:items-center sm:justify-between sm:px-6">
        <div className="flex items-center gap-3">
          <span className="font-semibold text-slate-200">EventHub</span>
          <span>Event Ticket Booking System</span>
        </div>

        <div className="flex flex-wrap items-center gap-4">
          <Link to="/" className="hover:text-slate-200">
            Browse Events
          </Link>
          <Link to="/bookings" className="hover:text-slate-200">
            My Bookings
          </Link>
          {health ? (
            <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-800 bg-slate-900 px-2.5 py-1 text-[11px] text-slate-300">
              <span
                className={`h-2 w-2 rounded-full ${
                  health.status === "ok" ? "bg-emerald-400" : "bg-amber-400"
                }`}
              />
              {health.service} · {health.database}
            </span>
          ) : (
            <span className="text-slate-500">API status unavailable</span>
          )}
        </div>
      </div>
    </footer>
  );
}
