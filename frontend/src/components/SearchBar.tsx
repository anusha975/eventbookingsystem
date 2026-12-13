import type { FormEvent } from "react";

interface SearchBarProps {
  name: string;
  venue: string;
  onNameChange: (value: string) => void;
  onVenueChange: (value: string) => void;
  onSearch: () => void;
  onClear: () => void;
}

export function SearchBar({
  name,
  venue,
  onNameChange,
  onVenueChange,
  onSearch,
  onClear,
}: SearchBarProps) {
  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    onSearch();
  };

  return (
    <form
      onSubmit={handleSubmit}
      className="grid gap-3 rounded-2xl border border-slate-800 bg-slate-900/70 p-4 sm:grid-cols-12"
    >
      <div className="sm:col-span-5">
        <label htmlFor="search-name" className="block text-xs font-medium text-slate-400">
          Event Name
        </label>
        <input
          id="search-name"
          type="text"
          value={name}
          onChange={(e) => onNameChange(e.target.value)}
          placeholder="Search concerts, summits, workshops..."
          className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
        />
      </div>

      <div className="sm:col-span-4">
        <label htmlFor="search-venue" className="block text-xs font-medium text-slate-400">
          Venue
        </label>
        <input
          id="search-venue"
          type="text"
          value={venue}
          onChange={(e) => onVenueChange(e.target.value)}
          placeholder="Arena, hall, city..."
          className="mt-1 w-full rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
        />
      </div>

      <div className="flex items-end gap-2 sm:col-span-3">
        <button
          type="submit"
          className="flex-1 rounded-xl bg-indigo-500 px-4 py-2 text-sm font-semibold text-white transition hover:bg-indigo-400"
        >
          Search
        </button>
        <button
          type="button"
          onClick={onClear}
          className="rounded-xl border border-slate-700 px-3 py-2 text-sm font-medium text-slate-300 transition hover:border-slate-500 hover:text-white"
        >
          Clear
        </button>
      </div>
    </form>
  );
}
