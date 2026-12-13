import { useState, type FormEvent } from "react";
import { ApiError } from "../services/apiClient";
import { bookEventTickets } from "../services/bookings";
import type { BookingResponse } from "../types/booking";
import type { EventItem } from "../types/event";
import { isEventStarted } from "./EventCard";

interface BookingModalProps {
  event: EventItem;
  onClose: () => void;
  onBooked: (booking: BookingResponse) => void;
}

export function BookingModal({ event, onClose, onBooked }: BookingModalProps) {
  const [ticketsInput, setTicketsInput] = useState("1");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmed, setConfirmed] = useState<BookingResponse | null>(null);

  const started = isEventStarted(event.event_datetime);
  const soldOut = event.available_seats <= 0;
  const parsedTickets = Number(ticketsInput);
  const isWholePositive =
    Number.isInteger(parsedTickets) &&
    parsedTickets >= 1 &&
    parsedTickets <= event.available_seats;
  const estimatedTotal = isWholePositive
    ? (Number(event.ticket_price) * parsedTickets).toFixed(2)
    : "0.00";

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!isWholePositive || started || soldOut) {
      setError(`Enter a whole ticket quantity between 1 and ${event.available_seats}.`);
      return;
    }

    setSubmitting(true);
    setError(null);
    try {
      const booking = await bookEventTickets(event.id, { tickets: parsedTickets });
      setConfirmed(booking);
      onBooked(booking);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Failed to complete booking. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm">
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="booking-modal-title"
        className="w-full max-w-md rounded-2xl border border-slate-800 bg-slate-900 p-6 shadow-2xl"
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 id="booking-modal-title" className="text-lg font-bold text-white">
              Book Tickets — {event.name}
            </h2>
            <p className="mt-1 text-xs text-slate-400">
              {event.venue} · {event.available_seats} seats available
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="rounded-lg border border-slate-700 px-2.5 py-1 text-xs text-slate-300 hover:text-white"
          >
            Close
          </button>
        </div>

        {confirmed ? (
          <div className="mt-5 space-y-4">
            <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4 text-sm text-emerald-200">
              <p className="font-semibold text-emerald-100">Booking Confirmed!</p>
              <p className="mt-1">
                Booking #{confirmed.id} · {confirmed.tickets} ticket(s) · Total $
                {Number(confirmed.total_price).toFixed(2)}
              </p>
            </div>
            <button
              type="button"
              onClick={onClose}
              className="w-full rounded-xl bg-indigo-500 py-2.5 text-sm font-semibold text-white hover:bg-indigo-400"
            >
              Done
            </button>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="mt-5 space-y-4">
            <div>
              <label
                htmlFor="modal-ticket-qty"
                className="block text-xs font-medium text-slate-300"
              >
                Ticket Quantity
              </label>
              <input
                id="modal-ticket-qty"
                type="number"
                min={1}
                max={Math.max(1, event.available_seats)}
                step={1}
                value={ticketsInput}
                onChange={(e) => setTicketsInput(e.target.value)}
                disabled={started || soldOut || submitting}
                className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-slate-100 focus:border-indigo-500 focus:outline-none"
              />
            </div>

            <div className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-950/70 px-4 py-3 text-sm">
              <span className="text-slate-400">Total Price</span>
              <span className="text-lg font-bold text-emerald-400">${estimatedTotal}</span>
            </div>

            {error && (
              <div
                role="alert"
                className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300"
              >
                {error}
              </div>
            )}

            <div className="flex gap-3">
              <button
                type="button"
                onClick={onClose}
                className="flex-1 rounded-xl border border-slate-700 py-2.5 text-sm font-medium text-slate-300 hover:text-white"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={started || soldOut || !isWholePositive || submitting}
                className="flex-1 rounded-xl bg-indigo-500 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-400 disabled:cursor-not-allowed disabled:bg-slate-800 disabled:text-slate-500"
              >
                {submitting ? "Booking..." : "Confirm Booking"}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
