import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { BookingModal } from "../components/BookingModal";
import { EmptyState } from "../components/EmptyState";
import { ErrorState } from "../components/ErrorState";
import { EventCard } from "../components/EventCard";
import { Filters, type EventFilterValues } from "../components/Filters";
import { LoadingState } from "../components/LoadingState";
import { SearchBar } from "../components/SearchBar";
import { useAuth } from "../context/AuthContext";
import { ApiError } from "../services/apiClient";
import { searchEvents } from "../services/events";
import type { BookingResponse } from "../types/booking";
import type { EventItem, PaginatedEventsResponse } from "../types/event";

const DEFAULT_FILTERS: EventFilterValues = {
  category: "",
  startDate: "",
  endDate: "",
  minPrice: "",
  maxPrice: "",
  sortBy: "event_datetime",
  sortOrder: "asc",
};

const PAGE_SIZE = 9;

export function HomePage() {
  const { user } = useAuth();
  const navigate = useNavigate();

  const [nameInput, setNameInput] = useState("");
  const [venueInput, setVenueInput] = useState("");
  const [filtersInput, setFiltersInput] = useState<EventFilterValues>(DEFAULT_FILTERS);

  const [appliedQuery, setAppliedQuery] = useState<{
    name: string;
    venue: string;
    filters: EventFilterValues;
    page: number;
  }>({
    name: "",
    venue: "",
    filters: DEFAULT_FILTERS,
    page: 1,
  });

  const [data, setData] = useState<PaginatedEventsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [bookingEvent, setBookingEvent] = useState<EventItem | null>(null);

  const loadEvents = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    try {
      const { name, venue, filters, page } = appliedQuery;
      const result = await searchEvents(
        {
          name,
          venue,
          category: filters.category,
          start_date: filters.startDate ? new Date(filters.startDate).toISOString() : undefined,
          end_date: filters.endDate ? new Date(filters.endDate).toISOString() : undefined,
          min_price: filters.minPrice,
          max_price: filters.maxPrice,
          sort_by: filters.sortBy,
          sort_order: filters.sortOrder,
          page,
          page_size: PAGE_SIZE,
        },
        signal
      );
      setData(result);
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return;
      }
      setError(err instanceof ApiError ? err.message : "Failed to load upcoming events.");
    } finally {
      if (!signal?.aborted) {
        setLoading(false);
      }
    }
  }, [appliedQuery]);

  useEffect(() => {
    const controller = new AbortController();
    void loadEvents(controller.signal);
    return () => controller.abort();
  }, [loadEvents]);

  const applySearch = () => {
    setAppliedQuery({
      name: nameInput,
      venue: venueInput,
      filters: filtersInput,
      page: 1,
    });
  };

  const resetAll = () => {
    setNameInput("");
    setVenueInput("");
    setFiltersInput(DEFAULT_FILTERS);
    setAppliedQuery({
      name: "",
      venue: "",
      filters: DEFAULT_FILTERS,
      page: 1,
    });
  };

  const handleBookClick = (event: EventItem) => {
    if (!user) {
      navigate("/login");
      return;
    }
    setBookingEvent(event);
  };

  const handleBooked = (booking: BookingResponse) => {
    setData((prev) =>
      prev
        ? {
            ...prev,
            items: prev.items.map((item) =>
              item.id === booking.event_id
                ? { ...item, available_seats: Math.max(0, item.available_seats - booking.tickets) }
                : item
            ),
          }
        : prev
    );
  };

  return (
    <div className="space-y-6">
      <section className="rounded-3xl border border-slate-800 bg-gradient-to-br from-slate-900 via-slate-900 to-indigo-950/50 p-6 sm:p-8">
        <span className="inline-block rounded-full bg-indigo-500/15 px-3 py-1 text-xs font-semibold text-indigo-300">
          Live Upcoming Events
        </span>
        <h1 className="mt-3 text-3xl font-extrabold tracking-tight text-white sm:text-4xl">
          Discover &amp; Book Unforgettable Events
        </h1>
        <p className="mt-2 max-w-2xl text-sm text-slate-300">
          Search concerts, conferences, and live experiences with real-time seat availability and instant booking confirmation.
        </p>
      </section>

      <SearchBar
        name={nameInput}
        venue={venueInput}
        onNameChange={setNameInput}
        onVenueChange={setVenueInput}
        onSearch={applySearch}
        onClear={resetAll}
      />

      <Filters
        values={filtersInput}
        onChange={setFiltersInput}
        onApply={applySearch}
        onReset={resetAll}
      />

      {loading && <LoadingState label="Loading upcoming events..." />}

      {!loading && error && (
        <ErrorState title="Could not load events" message={error} onRetry={() => void loadEvents()} />
      )}

      {!loading && !error && data && data.items.length === 0 && (
        <EmptyState
          title="No events found"
          description="No upcoming events matched your current search or filter criteria."
          action={
            <button
              type="button"
              onClick={resetAll}
              className="rounded-xl bg-indigo-500 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-400"
            >
              Reset Filters
            </button>
          }
        />
      )}

      {!loading && !error && data && data.items.length > 0 && (
        <>
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>
              Showing page {data.page} of {Math.max(1, data.total_pages)} ({data.total} event
              {data.total === 1 ? "" : "s"})
            </span>
          </div>

          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {data.items.map((event) => (
              <EventCard key={event.id} event={event} onBookClick={handleBookClick} />
            ))}
          </div>

          {data.total_pages > 1 && (
            <div className="flex items-center justify-center gap-3 pt-2">
              <button
                type="button"
                disabled={data.page <= 1}
                onClick={() =>
                  setAppliedQuery((prev) => ({ ...prev, page: Math.max(1, prev.page - 1) }))
                }
                className="rounded-xl border border-slate-700 px-4 py-2 text-xs font-semibold text-slate-200 transition hover:border-slate-500 disabled:cursor-not-allowed disabled:opacity-40"
              >
                Previous
              </button>
              <span className="text-xs text-slate-400">
                Page {data.page} / {data.total_pages}
              </span>
              <button
                type="button"
                disabled={data.page >= data.total_pages}
                onClick={() =>
                  setAppliedQuery((prev) => ({ ...prev, page: prev.page + 1 }))
                }
                className="rounded-xl border border-slate-700 px-4 py-2 text-xs font-semibold text-slate-200 transition hover:border-slate-500 disabled:cursor-not-allowed disabled:opacity-40"
              >
                Next
              </button>
            </div>
          )}
        </>
      )}

      {bookingEvent && (
        <BookingModal
          event={bookingEvent}
          onClose={() => setBookingEvent(null)}
          onBooked={handleBooked}
        />
      )}
    </div>
  );
}
