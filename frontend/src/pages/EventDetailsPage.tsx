import { useCallback, useEffect, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { BookingModal } from "../components/BookingModal";
import { ErrorState } from "../components/ErrorState";
import { formatEventDate, isEventStarted } from "../components/EventCard";
import { LoadingState } from "../components/LoadingState";
import { useAuth } from "../context/AuthContext";
import { ApiError } from "../services/apiClient";
import { fetchEventById } from "../services/events";
import type { BookingResponse } from "../types/booking";
import type { EventItem } from "../types/event";

export function EventDetailsPage() {
  const { id } = useParams<{ id: string }>();
  const { user } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const [event, setEvent] = useState<EventItem | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);

  const loadEvent = useCallback(
    async (signal?: AbortSignal) => {
      if (!id) {
        setError("Invalid event ID.");
        setLoading(false);
        return;
      }
      setLoading(true);
      setError(null);
      try {
        const result = await fetchEventById(id, signal);
        setEvent(result);
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setError(err instanceof ApiError ? err.message : "Failed to load event details.");
      } finally {
        if (!signal?.aborted) {
          setLoading(false);
        }
      }
    },
    [id]
  );

  useEffect(() => {
    const controller = new AbortController();
    void loadEvent(controller.signal);
    return () => controller.abort();
  }, [loadEvent]);

  if (loading) {
    return <LoadingState label="Loading event details..." />;
  }

  if (error || !event) {
    return (
      <div className="space-y-4">
        <ErrorState
          title="Event unavailable"
          message={error ?? "Event not found."}
          onRetry={() => void loadEvent()}
        />
        <Link to="/" className="inline-block text-sm font-medium text-indigo-300 hover:text-indigo-200">
          ← Back to Events
        </Link>
      </div>
    );
  }

  const started = isEventStarted(event.event_datetime);
  const soldOut = event.available_seats <= 0;
  const disabled = started || soldOut;

  let buttonText = "Book Tickets";
  if (started) {
    buttonText = "Event Started";
  } else if (soldOut) {
    buttonText = "Sold Out";
  }

  const handleBookOpen = () => {
    if (!user) {
      navigate("/login", { state: { from: location } });
      return;
    }
    setModalOpen(true);
  };

  const handleBooked = (booking: BookingResponse) => {
    setEvent((prev) =>
      prev
        ? { ...prev, available_seats: Math.max(0, prev.available_seats - booking.tickets) }
        : prev
    );
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <Link to="/" className="inline-flex items-center text-xs font-semibold text-indigo-300 hover:text-indigo-200">
        ← Back to Upcoming Events
      </Link>

      <section className="rounded-3xl border border-slate-800 bg-slate-900/70 p-6 shadow-xl sm:p-8">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="rounded-full bg-indigo-500/15 px-3 py-1 text-xs font-semibold text-indigo-300">
            {event.category}
          </span>
          <span className="font-mono text-xs text-slate-400">{event.event_code}</span>
        </div>

        <h1 className="mt-4 text-3xl font-extrabold text-white">{event.name}</h1>

        <dl className="mt-6 grid gap-4 rounded-2xl border border-slate-800 bg-slate-950/60 p-5 sm:grid-cols-2">
          <div>
            <dt className="text-xs text-slate-400">Venue</dt>
            <dd className="mt-1 text-sm font-semibold text-slate-100">{event.venue}</dd>
          </div>
          <div>
            <dt className="text-xs text-slate-400">Date &amp; Time</dt>
            <dd className="mt-1 text-sm font-semibold text-slate-100">
              {formatEventDate(event.event_datetime)}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-slate-400">Ticket Price</dt>
            <dd className="mt-1 text-lg font-bold text-emerald-400">
              {Number(event.ticket_price) === 0
                ? "Free"
                : `$${Number(event.ticket_price).toFixed(2)}`}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-slate-400">Availability</dt>
            <dd className={`mt-1 text-sm font-semibold ${soldOut ? "text-rose-400" : "text-slate-100"}`}>
              {soldOut ? "Sold Out" : `${event.available_seats} seats available`}
            </dd>
          </div>
        </dl>

        <div className="mt-6 flex flex-wrap items-center justify-between gap-4">
          {!user && !disabled && (
            <p className="text-xs text-slate-400">Sign in required to reserve tickets.</p>
          )}
          <button
            type="button"
            disabled={disabled}
            onClick={handleBookOpen}
            className="ml-auto rounded-xl bg-indigo-500 px-6 py-3 text-sm font-semibold text-white transition hover:bg-indigo-400 disabled:cursor-not-allowed disabled:bg-slate-800 disabled:text-slate-500"
          >
            {buttonText}
          </button>
        </div>
      </section>

      {modalOpen && (
        <BookingModal
          event={event}
          onClose={() => setModalOpen(false)}
          onBooked={handleBooked}
        />
      )}
    </div>
  );
}
