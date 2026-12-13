import { Link } from "react-router-dom";
import type { EventItem } from "../types/event";

interface EventCardProps {
  event: EventItem;
  onBookClick: (event: EventItem) => void;
}

export function formatEventDate(isoString: string): string {
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) {
    return isoString;
  }
  return date.toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

export function isEventStarted(isoString: string): boolean {
  return new Date(isoString).getTime() <= Date.now();
}

export function EventCard({ event, onBookClick }: EventCardProps) {
  const started = isEventStarted(event.event_datetime);
  const soldOut = event.available_seats <= 0;
  const bookingDisabled = started || soldOut;

  let bookLabel = "Book Tickets";
  if (started) {
    bookLabel = "Event Started";
  } else if (soldOut) {
    bookLabel = "Sold Out";
  }

  return (
    <article className="flex flex-col justify-between rounded-2xl border border-slate-800 bg-slate-900/70 p-5 shadow-lg transition hover:border-indigo-500/40">
      <div>
        <div className="flex items-center justify-between gap-2">
          <span className="rounded-full bg-indigo-500/15 px-2.5 py-0.5 text-xs font-semibold text-indigo-300">
            {event.category}
          </span>
          <span className="font-mono text-[11px] text-slate-500">{event.event_code}</span>
        </div>

        <h2 className="mt-3 text-lg font-bold text-white">{event.name}</h2>
        <p className="mt-1 text-sm text-slate-400">{event.venue}</p>
        <p className="mt-2 text-xs font-medium text-slate-300">
          {formatEventDate(event.event_datetime)}
        </p>
      </div>

      <div className="mt-5 border-t border-slate-800/80 pt-4">
        <div className="flex items-center justify-between text-sm">
          <span className="text-lg font-bold text-emerald-400">
            {Number(event.ticket_price) === 0
              ? "Free"
              : `$${Number(event.ticket_price).toFixed(2)}`}
          </span>
          <span
            className={`text-xs font-medium ${
              soldOut ? "text-rose-400" : "text-slate-300"
            }`}
          >
            {soldOut ? "Sold Out" : `${event.available_seats} seats left`}
          </span>
        </div>

        <div className="mt-4 flex gap-2">
          <Link
            to={`/events/${event.id}`}
            className="flex-1 rounded-xl border border-slate-700 px-3 py-2 text-center text-xs font-semibold text-slate-200 transition hover:border-slate-500 hover:text-white"
          >
            View Details
          </Link>
          <button
            type="button"
            disabled={bookingDisabled}
            onClick={() => onBookClick(event)}
            className="flex-1 rounded-xl bg-indigo-500 px-3 py-2 text-xs font-semibold text-white transition hover:bg-indigo-400 disabled:cursor-not-allowed disabled:bg-slate-800 disabled:text-slate-500"
          >
            {bookLabel}
          </button>
        </div>
      </div>
    </article>
  );
}
