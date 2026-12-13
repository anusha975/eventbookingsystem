import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { formatEventDate, isEventStarted } from "../components/EventCard";
import { LoadingState } from "../components/LoadingState";
import { ApiError } from "../services/apiClient";
import { cancelBooking, fetchMyBookings } from "../services/bookings";
import type { BookingDetailResponse } from "../types/booking";

export function MyBookingsPage() {
  const [bookings, setBookings] = useState<BookingDetailResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [cancellingId, setCancellingId] = useState<number | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const loadBookings = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    try {
      const items = await fetchMyBookings(signal);
      setBookings(items);
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return;
      }
      setError(err instanceof ApiError ? err.message : "Failed to load your bookings.");
    } finally {
      if (!signal?.aborted) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadBookings(controller.signal);
    return () => controller.abort();
  }, [loadBookings]);

  const handleCancel = async (bookingId: number) => {
    setCancellingId(bookingId);
    setActionError(null);
    try {
      const updated = await cancelBooking(bookingId);
      setBookings((prev) =>
        prev.map((item) =>
          item.id === bookingId ? { ...item, status: updated.status } : item
        )
      );
    } catch (err) {
      setActionError(
        err instanceof ApiError ? err.message : "Could not cancel booking. Please try again."
      );
    } finally {
      setCancellingId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">My Bookings</h1>
        <p className="mt-1 text-sm text-slate-400">
          View your confirmed and cancelled ticket reservations.
        </p>
      </div>

      {actionError && <ErrorState title="Cancellation failed" message={actionError} />}

      {loading && <LoadingState label="Loading your bookings..." />}

      {!loading && error && (
        <ErrorState title="Could not load bookings" message={error} onRetry={() => void loadBookings()} />
      )}

      {!loading && !error && bookings.length === 0 && (
        <EmptyState
          title="No bookings yet"
          description="Explore upcoming events and reserve your seats in seconds."
          action={
            <Link
              to="/"
              className="rounded-xl bg-indigo-500 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-400"
            >
              Browse Events
            </Link>
          }
        />
      )}

      {!loading && !error && bookings.length > 0 && (
        <div className="space-y-4">
          {bookings.map((booking) => {
            const canCancel =
              booking.status === "confirmed" && !isEventStarted(booking.event.event_datetime);

            return (
              <article
                key={booking.id}
                className="flex flex-col justify-between gap-4 rounded-2xl border border-slate-800 bg-slate-900/70 p-5 sm:flex-row sm:items-center"
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-xs font-semibold capitalize ${
                        booking.status === "confirmed"
                          ? "bg-emerald-500/15 text-emerald-300"
                          : "bg-slate-700/60 text-slate-300"
                      }`}
                    >
                      {booking.status}
                    </span>
                    <span className="font-mono text-xs text-slate-400">
                      {booking.event.event_code}
                    </span>
                  </div>
                  <h2 className="text-lg font-bold text-white">{booking.event.name}</h2>
                  <p className="text-xs text-slate-400">
                    {booking.event.venue} · {formatEventDate(booking.event.event_datetime)}
                  </p>
                  <p className="text-xs text-slate-300">
                    {booking.tickets} ticket(s) · Total ${Number(booking.total_price).toFixed(2)}
                  </p>
                </div>

                <div className="flex items-center gap-3">
                  <Link
                    to={`/events/${booking.event_id}`}
                    className="rounded-xl border border-slate-700 px-3 py-2 text-xs font-semibold text-slate-200 hover:border-slate-500 hover:text-white"
                  >
                    Event Details
                  </Link>
                  {canCancel && (
                    <button
                      type="button"
                      disabled={cancellingId === booking.id}
                      onClick={() => void handleCancel(booking.id)}
                      className="rounded-xl border border-rose-500/40 bg-rose-500/15 px-3.5 py-2 text-xs font-semibold text-rose-200 transition hover:bg-rose-500/25 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      {cancellingId === booking.id ? "Cancelling..." : "Cancel Booking"}
                    </button>
                  )}
                </div>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
