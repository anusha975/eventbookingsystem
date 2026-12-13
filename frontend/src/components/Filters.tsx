import type { EventSortField, SortOrder } from "../types/event";

export interface EventFilterValues {
  category: string;
  startDate: string;
  endDate: string;
  minPrice: string;
  maxPrice: string;
  sortBy: EventSortField;
  sortOrder: SortOrder;
}

interface FiltersProps {
  values: EventFilterValues;
  onChange: (next: EventFilterValues) => void;
  onApply: () => void;
  onReset: () => void;
}

export function Filters({ values, onChange, onApply, onReset }: FiltersProps) {
  const update = <K extends keyof EventFilterValues>(key: K, value: EventFilterValues[K]) => {
    onChange({ ...values, [key]: value });
  };

  return (
    <section
      aria-label="Event filters"
      className="rounded-2xl border border-slate-800 bg-slate-900/50 p-4"
    >
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div>
          <label htmlFor="filter-category" className="block text-xs font-medium text-slate-400">
            Category
          </label>
          <input
            id="filter-category"
            type="text"
            value={values.category}
            onChange={(e) => update("category", e.target.value)}
            placeholder="e.g. Music, Technology"
            className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <div>
          <label htmlFor="filter-start-date" className="block text-xs font-medium text-slate-400">
            From Date
          </label>
          <input
            id="filter-start-date"
            type="datetime-local"
            value={values.startDate}
            onChange={(e) => update("startDate", e.target.value)}
            className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <div>
          <label htmlFor="filter-end-date" className="block text-xs font-medium text-slate-400">
            To Date
          </label>
          <input
            id="filter-end-date"
            type="datetime-local"
            value={values.endDate}
            onChange={(e) => update("endDate", e.target.value)}
            className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <div className="grid grid-cols-2 gap-2">
          <div>
            <label htmlFor="filter-min-price" className="block text-xs font-medium text-slate-400">
              Min Price
            </label>
            <input
              id="filter-min-price"
              type="number"
              min="0"
              step="0.01"
              value={values.minPrice}
              onChange={(e) => update("minPrice", e.target.value)}
              placeholder="0"
              className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:border-indigo-500 focus:outline-none"
            />
          </div>
          <div>
            <label htmlFor="filter-max-price" className="block text-xs font-medium text-slate-400">
              Max Price
            </label>
            <input
              id="filter-max-price"
              type="number"
              min="0"
              step="0.01"
              value={values.maxPrice}
              onChange={(e) => update("maxPrice", e.target.value)}
              placeholder="500"
              className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 focus:border-indigo-500 focus:outline-none"
            />
          </div>
        </div>
      </div>

      <div className="mt-3 flex flex-wrap items-end justify-between gap-3 border-t border-slate-800/80 pt-3">
        <div className="flex flex-wrap items-center gap-3">
          <div>
            <label htmlFor="filter-sort-by" className="mr-2 text-xs font-medium text-slate-400">
              Sort By
            </label>
            <select
              id="filter-sort-by"
              value={values.sortBy}
              onChange={(e) => update("sortBy", e.target.value as EventSortField)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-indigo-500 focus:outline-none"
            >
              <option value="event_datetime">Date &amp; Time</option>
              <option value="ticket_price">Ticket Price</option>
              <option value="name">Event Name</option>
              <option value="available_seats">Available Seats</option>
            </select>
          </div>

          <div>
            <label htmlFor="filter-sort-order" className="mr-2 text-xs font-medium text-slate-400">
              Order
            </label>
            <select
              id="filter-sort-order"
              value={values.sortOrder}
              onChange={(e) => update("sortOrder", e.target.value as SortOrder)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-indigo-500 focus:outline-none"
            >
              <option value="asc">Ascending</option>
              <option value="desc">Descending</option>
            </select>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onApply}
            className="rounded-lg bg-slate-800 px-3.5 py-1.5 text-xs font-semibold text-slate-100 transition hover:bg-slate-700"
          >
            Apply Filters
          </button>
          <button
            type="button"
            onClick={onReset}
            className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-400 transition hover:text-white"
          >
            Reset
          </button>
        </div>
      </div>
    </section>
  );
}
