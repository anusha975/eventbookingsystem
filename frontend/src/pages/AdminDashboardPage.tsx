import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { formatEventDate } from "../components/EventCard";
import { LoadingState } from "../components/LoadingState";
import {
  NotificationBanner,
  type NotificationState,
} from "../components/NotificationBanner";
import { ApiError } from "../services/apiClient";
import {
  addEventSeats,
  createEvent,
  deleteEvent,
  fetchUpcomingEvents,
  updateEvent,
} from "../services/events";
import type { EventItem, EventMutationPayload } from "../types/event";

interface EventFormState {
  event_code: string;
  name: string;
  venue: string;
  category: string;
  event_datetime: string;
  ticket_price: string;
  available_seats: string;
}

const EMPTY_FORM: EventFormState = {
  event_code: "",
  name: "",
  venue: "",
  category: "",
  event_datetime: "",
  ticket_price: "",
  available_seats: "",
};

function toDatetimeLocalValue(isoString: string): string {
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) {
    return "";
  }
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(
    date.getHours()
  )}:${pad(date.getMinutes())}`;
}

function validateEventForm(form: EventFormState): string | null {
  if (
    !form.event_code.trim() ||
    !form.name.trim() ||
    !form.venue.trim() ||
    !form.category.trim()
  ) {
    return "Event code, name, venue, and category are required.";
  }

  const parsedDate = new Date(form.event_datetime);
  if (Number.isNaN(parsedDate.getTime()) || parsedDate.getTime() <= Date.now()) {
    return "Event date & time must be in the future.";
  }

  const price = Number(form.ticket_price);
  if (!Number.isFinite(price) || price < 0) {
    return "Ticket price must be a non-negative amount.";
  }

  const seats = Number(form.available_seats);
  if (!Number.isInteger(seats) || seats < 0) {
    return "Available seats must be a non-negative whole number.";
  }

  return null;
}

export function AdminDashboardPage() {
  const [events, setEvents] = useState<EventItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [form, setForm] = useState<EventFormState>(EMPTY_FORM);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const [seatInputs, setSeatInputs] = useState<Record<number, string>>({});
  const [notification, setNotification] = useState<NotificationState | null>(null);
  const [confirmDeleteEvent, setConfirmDeleteEvent] = useState<EventItem | null>(null);
  const [deleting, setDeleting] = useState(false);

  const loadEvents = useCallback(async (signal?: AbortSignal, silent = false) => {
    if (!silent) {
      setLoading(true);
    }
    setError(null);
    try {
      const list = await fetchUpcomingEvents(signal);
      setEvents(list);
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return;
      }
      setError(err instanceof ApiError ? err.message : "Failed to load events.");
    } finally {
      if (!signal?.aborted && !silent) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadEvents(controller.signal);
    return () => controller.abort();
  }, [loadEvents]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    setNotification(null);

    const validationError = validateEventForm(form);
    if (validationError) {
      setFormError(validationError);
      return;
    }

    const payload: EventMutationPayload = {
      event_code: form.event_code.trim(),
      name: form.name.trim(),
      venue: form.venue.trim(),
      category: form.category.trim(),
      event_datetime: new Date(form.event_datetime).toISOString(),
      ticket_price: form.ticket_price,
      available_seats: Number(form.available_seats),
    };

    setSubmitting(true);
    try {
      if (editingId !== null) {
        const updated = await updateEvent(editingId, payload);
        setEditingId(null);
        setForm(EMPTY_FORM);
        await loadEvents(undefined, true);
        setNotification({
          type: "success",
          message: `Event ${updated.event_code} updated successfully.`,
        });
      } else {
        const created = await createEvent(payload);
        setForm(EMPTY_FORM);
        await loadEvents(undefined, true);
        setNotification({
          type: "success",
          message: `Event ${created.event_code} created successfully.`,
        });
      }
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Failed to save event.");
    } finally {
      setSubmitting(false);
    }
  };

  const startEdit = (event: EventItem) => {
    setEditingId(event.id);
    setFormError(null);
    setForm({
      event_code: event.event_code,
      name: event.name,
      venue: event.venue,
      category: event.category,
      event_datetime: toDatetimeLocalValue(event.event_datetime),
      ticket_price: String(event.ticket_price),
      available_seats: String(event.available_seats),
    });
  };

  const handleConfirmDelete = async () => {
    if (!confirmDeleteEvent) {
      return;
    }
    const target = confirmDeleteEvent;
    setDeleting(true);
    setNotification(null);
    setFormError(null);
    try {
      await deleteEvent(target.id);
      if (editingId === target.id) {
        setEditingId(null);
        setForm(EMPTY_FORM);
      }
      setConfirmDeleteEvent(null);
      await loadEvents(undefined, true);
      setNotification({
        type: "success",
        message: `Event ${target.event_code} deleted successfully.`,
      });
    } catch (err) {
      setConfirmDeleteEvent(null);
      setNotification({
        type: "error",
        message: err instanceof ApiError ? err.message : "Could not delete event.",
      });
    } finally {
      setDeleting(false);
    }
  };

  const handleAddSeats = async (event: EventItem) => {
    setNotification(null);
    setFormError(null);
    const raw = seatInputs[event.id] ?? "";
    const seats = Number(raw);
    if (!Number.isInteger(seats) || seats < 1) {
      setNotification({
        type: "error",
        message: "Seats to add must be a positive whole number.",
      });
      return;
    }

    try {
      const updated = await addEventSeats(event.id, seats);
      setSeatInputs((prev) => ({ ...prev, [event.id]: "" }));
      await loadEvents(undefined, true);
      setNotification({
        type: "success",
        message: `Added ${seats} seats to ${updated.event_code}.`,
      });
    } catch (err) {
      setNotification({
        type: "error",
        message: err instanceof ApiError ? err.message : "Could not add seats.",
      });
    }
  };

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-bold text-white">Admin Dashboard</h1>
        <p className="mt-1 text-sm text-slate-400">
          Create, update, delete events, and replenish ticket inventory.
        </p>
      </div>

      {notification && (
        <NotificationBanner
          notification={notification}
          onDismiss={() => setNotification(null)}
        />
      )}

      <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6">
        <h2 className="text-lg font-bold text-white">
          {editingId !== null ? "Edit Event" : "Create New Event"}
        </h2>

        <form onSubmit={handleSubmit} className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <div>
            <label htmlFor="admin-event-code" className="block text-xs font-medium text-slate-300">
              Event Code
            </label>
            <input
              id="admin-event-code"
              type="text"
              required
              value={form.event_code}
              onChange={(e) => setForm({ ...form, event_code: e.target.value })}
              placeholder="EVT-2027-001"
              className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="admin-event-name" className="block text-xs font-medium text-slate-300">
              Event Name
            </label>
            <input
              id="admin-event-name"
              type="text"
              required
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              placeholder="Global Dev Summit"
              className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="admin-venue" className="block text-xs font-medium text-slate-300">
              Venue
            </label>
            <input
              id="admin-venue"
              type="text"
              required
              value={form.venue}
              onChange={(e) => setForm({ ...form, venue: e.target.value })}
              placeholder="Grand Convention Hall"
              className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="admin-category" className="block text-xs font-medium text-slate-300">
              Category
            </label>
            <input
              id="admin-category"
              type="text"
              required
              value={form.category}
              onChange={(e) => setForm({ ...form, category: e.target.value })}
              placeholder="Technology"
              className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="admin-datetime" className="block text-xs font-medium text-slate-300">
              Date &amp; Time
            </label>
            <input
              id="admin-datetime"
              type="datetime-local"
              required
              value={form.event_datetime}
              onChange={(e) => setForm({ ...form, event_datetime: e.target.value })}
              className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor="admin-price" className="block text-xs font-medium text-slate-300">
                Ticket Price
              </label>
              <input
                id="admin-price"
                type="number"
                min="0"
                step="0.01"
                required
                value={form.ticket_price}
                onChange={(e) => setForm({ ...form, ticket_price: e.target.value })}
                placeholder="49.99"
                className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:border-indigo-500 focus:outline-none"
              />
            </div>

            <div>
              <label htmlFor="admin-seats" className="block text-xs font-medium text-slate-300">
                Available Seats
              </label>
              <input
                id="admin-seats"
                type="number"
                min="0"
                step="1"
                required
                value={form.available_seats}
                onChange={(e) => setForm({ ...form, available_seats: e.target.value })}
                placeholder="100"
                className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:border-indigo-500 focus:outline-none"
              />
            </div>
          </div>

          {formError && (
            <div
              role="alert"
              className="sm:col-span-2 lg:col-span-3 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300"
            >
              {formError}
            </div>
          )}

          <div className="flex items-center gap-3 sm:col-span-2 lg:col-span-3">
            <button
              type="submit"
              disabled={submitting}
              className="rounded-xl bg-indigo-500 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-400 disabled:opacity-50"
            >
              {editingId !== null ? "Save Changes" : "Create Event"}
            </button>
            {editingId !== null && (
              <button
                type="button"
                onClick={() => {
                  setEditingId(null);
                  setForm(EMPTY_FORM);
                  setFormError(null);
                }}
                className="rounded-xl border border-slate-700 px-4 py-2.5 text-sm font-medium text-slate-300 hover:text-white"
              >
                Cancel Edit
              </button>
            )}
          </div>
        </form>
      </section>

      {loading && <LoadingState label="Loading managed events..." />}

      {!loading && error && (
        <ErrorState title="Could not load events" message={error} onRetry={() => void loadEvents()} />
      )}

      {!loading && !error && events.length === 0 && (
        <EmptyState
          title="No upcoming events"
          description="Use the form above to publish your first EventHub event."
        />
      )}

      {!loading && !error && events.length > 0 && (
        <section className="space-y-3">
          <h2 className="text-lg font-bold text-white">Upcoming Events ({events.length})</h2>
          <div className="space-y-3">
            {events.map((evt) => (
              <article
                key={evt.id}
                className="flex flex-col justify-between gap-4 rounded-2xl border border-slate-800 bg-slate-900/70 p-4 lg:flex-row lg:items-center"
              >
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs text-indigo-300">{evt.event_code}</span>
                    <span className="rounded-full bg-slate-800 px-2 py-0.5 text-xs text-slate-300">
                      {evt.category}
                    </span>
                    <span className="text-xs font-semibold text-emerald-400">
                      ${Number(evt.ticket_price).toFixed(2)}
                    </span>
                    <span className="text-xs text-slate-300">{evt.available_seats} seats</span>
                  </div>
                  <h3 className="mt-1 text-base font-bold text-white">{evt.name}</h3>
                  <p className="text-xs text-slate-400">
                    {evt.venue} · {formatEventDate(evt.event_datetime)}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <div className="flex items-center gap-1.5">
                    <input
                      type="number"
                      min={1}
                      step={1}
                      aria-label={`Add seats for ${evt.event_code}`}
                      value={seatInputs[evt.id] ?? ""}
                      onChange={(e) =>
                        setSeatInputs((prev) => ({ ...prev, [evt.id]: e.target.value }))
                      }
                      placeholder="+seats"
                      className="w-20 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-indigo-500 focus:outline-none"
                    />
                    <button
                      type="button"
                      onClick={() => void handleAddSeats(evt)}
                      className="rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-3 py-1.5 text-xs font-semibold text-emerald-200 hover:bg-emerald-500/25"
                    >
                      Add Seats
                    </button>
                  </div>

                  <button
                    type="button"
                    onClick={() => startEdit(evt)}
                    className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:border-slate-500 hover:text-white"
                  >
                    Edit
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmDeleteEvent(evt)}
                    className="rounded-lg border border-rose-500/40 bg-rose-500/15 px-3 py-1.5 text-xs font-semibold text-rose-200 hover:bg-rose-500/25"
                  >
                    Delete
                  </button>
                </div>
              </article>
            ))}
          </div>
        </section>
      )}

      {confirmDeleteEvent && (
        <ConfirmDialog
          title="Delete Event"
          message={`Are you sure you want to delete "${confirmDeleteEvent.name}" (${confirmDeleteEvent.event_code})? This action cannot be undone.`}
          confirmLabel="Confirm Delete"
          busy={deleting}
          onConfirm={() => void handleConfirmDelete()}
          onCancel={() => setConfirmDeleteEvent(null)}
        />
      )}
    </div>
  );
}
