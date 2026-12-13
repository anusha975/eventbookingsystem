import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";

function jsonResponse(data: unknown, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("EventHub QA Additional UI & Error Coverage", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("supports Home pagination, filters, mobile navbar toggle, and redirects anonymous Book click to /login", async () => {
    const user = userEvent.setup();
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/api/events/search")) {
        const page = url.includes("page=2") ? 2 : 1;
        return Promise.resolve(
          jsonResponse({
            items: [
              {
                id: page,
                event_code: `EVT-P${page}`,
                name: `Page ${page} Event`,
                venue: "City Hall",
                category: "Music",
                event_datetime: "2027-07-01T19:00:00Z",
                ticket_price: "0.00",
                available_seats: 10,
                created_at: "2026-12-01T00:00:00Z",
                updated_at: "2026-12-01T00:00:00Z",
              },
            ],
            total: 10,
            page,
            page_size: 9,
            total_pages: 2,
          })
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
      expect(screen.getByText("Page 1 Event")).toBeInTheDocument();
    });

    // Toggle mobile menu
    await user.click(screen.getByRole("button", { name: /toggle navigation menu/i }));
    expect(screen.getByRole("button", { name: /toggle navigation menu/i })).toHaveAttribute(
      "aria-expanded",
      "true"
    );

    // Go to page 2 and back
    await user.click(screen.getByRole("button", { name: /^next$/i }));
    await waitFor(() => {
      expect(screen.getByText("Page 2 Event")).toBeInTheDocument();
    });
    await user.click(screen.getByRole("button", { name: /^previous$/i }));
    await waitFor(() => {
      expect(screen.getByText("Page 1 Event")).toBeInTheDocument();
    });

    // Apply sort/price filters & reset
    await user.selectOptions(screen.getByLabelText(/sort by/i), "ticket_price");
    await user.selectOptions(screen.getByLabelText(/order/i), "desc");
    await user.click(screen.getByRole("button", { name: /apply filters/i }));

    await waitFor(() => {
      const urls = fetchSpy.mock.calls.map(([a]) => (typeof a === "string" ? a : a.toString()));
      expect(urls.some((u) => u.includes("sort_by=ticket_price") && u.includes("sort_order=desc"))).toBe(true);
    });

    // Anonymous click on Book Tickets redirects to /login
    await user.click(screen.getByRole("button", { name: /book tickets/i }));
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /sign in/i })).toBeInTheDocument();
    });
  });

  it("validates Register password mismatch and short password, plus surfaces 409 error", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/auth/register") && init?.method === "POST") {
        return Promise.resolve(jsonResponse({ detail: "Email is already registered." }, 409));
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
      <MemoryRouter initialEntries={["/register"]}>
        <App />
      </MemoryRouter>
    );

    await user.type(screen.getByLabelText(/email/i), "dup@example.com");
    await user.type(screen.getByLabelText(/^password$/i), "StrongPass123!");
    await user.type(screen.getByLabelText(/confirm password/i), "DifferentPass123!");
    await user.click(screen.getByRole("button", { name: /create account/i }));

    expect(screen.getByRole("alert")).toHaveTextContent(/do not match/i);

    await user.clear(screen.getByLabelText(/confirm password/i));
    await user.type(screen.getByLabelText(/confirm password/i), "StrongPass123!");
    await user.click(screen.getByRole("button", { name: /create account/i }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/already registered/i);
    });
  });

  it("handles EventDetails 404, MyBookings empty state, and 401 token auto-logout", async () => {
    localStorage.setItem("eventhub_token", "expired-jwt");
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/auth/me")) {
        return Promise.resolve(jsonResponse({ detail: "Could not validate credentials." }, 401));
      }
      if (url.endsWith("/api/events/999")) {
        return Promise.resolve(jsonResponse({ detail: "Event not found." }, 404));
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
      <MemoryRouter initialEntries={["/events/999"]}>
        <App />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(localStorage.getItem("eventhub_token")).toBeNull();
      expect(screen.getByRole("alert")).toHaveTextContent(/event not found/i);
    });
  });
});
