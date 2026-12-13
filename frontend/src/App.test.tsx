import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";

function jsonResponse(data: unknown, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("EventHub SPA — Home, Search, Filters & States", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders navbar, footer health status, and upcoming events from /api/events/search", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/api/events/search")) {
        return Promise.resolve(
          jsonResponse({
            items: [
              {
                id: 1,
                event_code: "EVT-100",
                name: "Cloud Native Summit",
                venue: "Grand Arena",
                category: "Technology",
                event_datetime: "2027-06-15T18:00:00Z",
                ticket_price: "75.00",
                available_seats: 40,
                created_at: "2026-12-01T00:00:00Z",
                updated_at: "2026-12-01T00:00:00Z",
              },
            ],
            total: 1,
            page: 1,
            page_size: 9,
            total_pages: 1,
          })
        );
      }
      if (url.endsWith("/health")) {
        return Promise.resolve(
          jsonResponse({
            status: "ok",
            service: "EventHub API",
            environment: "development",
            version: "0.1.0",
            database: "connected",
          })
        );
      }
      return Promise.reject(new Error(`Unexpected fetch: ${url}`));
    });

    render(
      <MemoryRouter initialEntries={["/"]}>
        <App />
      </MemoryRouter>
    );

    expect(screen.getByRole("navigation")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /login/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /register/i })).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText("Cloud Native Summit")).toBeInTheDocument();
    });
    expect(screen.getByText(/Grand Arena/i)).toBeInTheDocument();
    expect(screen.getByText(/40 seats left/i)).toBeInTheDocument();
    expect(screen.getByText(/EventHub API/i)).toBeInTheDocument();
  });

  it("submits search and filter parameters to /api/events/search and shows empty state", async () => {
    const user = userEvent.setup();
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/api/events/search")) {
        return Promise.resolve(
          jsonResponse({ items: [], total: 0, page: 1, page_size: 9, total_pages: 0 })
        );
      }
      return Promise.resolve(
        jsonResponse({
          status: "ok",
          service: "EventHub API",
          environment: "development",
          version: "0.1.0",
          database: "connected",
        })
      );
    });

    render(
      <MemoryRouter initialEntries={["/"]}>
        <App />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/no events found/i)).toBeInTheDocument();
    });

    await user.type(screen.getByLabelText(/event name/i), "Jazz");
    await user.type(screen.getByLabelText(/venue/i), "Arena");
    await user.type(screen.getByLabelText(/category/i), "Music");
    await user.click(screen.getByRole("button", { name: /search/i }));

    await waitFor(() => {
      const searchCalls = fetchSpy.mock.calls
        .map(([arg]) => (typeof arg === "string" ? arg : arg.toString()))
        .filter((u) => u.includes("/api/events/search"));
      expect(searchCalls.some((u) => u.includes("name=Jazz") && u.includes("venue=Arena") && u.includes("category=Music"))).toBe(true);
    });
  });

  it("renders error state when event loading fails", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/api/events/search")) {
        return Promise.resolve(jsonResponse({ detail: "Database unavailable" }, 503));
      }
      return Promise.resolve(
        jsonResponse({
          status: "ok",
          service: "EventHub API",
          environment: "development",
          version: "0.1.0",
          database: "disconnected",
        })
      );
    });

    render(
      <MemoryRouter initialEntries={["/"]}>
        <App />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByRole("alert")).toBeInTheDocument();
    });
    expect(screen.getByText(/database unavailable/i)).toBeInTheDocument();
  });
});
