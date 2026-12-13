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

describe("EventHub Booking & Cancellation Flows", () => {
  beforeEach(() => {
    localStorage.setItem("eventhub_token", "valid-user-token");
  });

  afterEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it("allows ticket selection on Event Details and books via POST /api/events/{id}/book", async () => {
    const user = userEvent.setup();
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/auth/me")) {
        return Promise.resolve(
          jsonResponse({
            id: 5,
            email: "buyer@example.com",
            role: "user",
            created_at: "2026-12-12T00:00:00Z",
          })
        );
      }
      if (url.endsWith("/api/events/10")) {
        return Promise.resolve(
          jsonResponse({
            id: 10,
            event_code: "EVT-10",
            name: "Indie Concert",
            venue: "Skyline Stage",
            category: "Music",
            event_datetime: "2027-08-10T20:00:00Z",
            ticket_price: "50.00",
            available_seats: 12,
            created_at: "2026-12-01T00:00:00Z",
            updated_at: "2026-12-01T00:00:00Z",
          })
        );
      }
      if (url.endsWith("/api/events/10/book") && init?.method === "POST") {
        return Promise.resolve(
          jsonResponse(
            {
              id: 99,
              user_id: 5,
              event_id: 10,
              tickets: 2,
              total_price: "100.00",
              booking_datetime: "2026-12-12T19:30:00Z",
              status: "confirmed",
            },
            201
          )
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
      <MemoryRouter initialEntries={["/events/10"]}>
        <App />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Indie Concert" })).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: /book tickets/i }));

    const qtyInput = screen.getByLabelText(/ticket quantity/i);
    await user.clear(qtyInput);
    await user.type(qtyInput, "2");
    expect(screen.getByText(/\$100\.00/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /confirm booking/i }));

    await waitFor(() => {
      expect(screen.getByText(/booking confirmed/i)).toBeInTheDocument();
    });
    expect(fetchSpy).toHaveBeenCalledWith(
      expect.stringContaining("/api/events/10/book"),
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ tickets: 2 }),
      })
    );
  });

  it("disables booking button for sold-out and already-started events", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/auth/me")) {
        return Promise.resolve(
          jsonResponse({
            id: 5,
            email: "buyer@example.com",
            role: "user",
            created_at: "2026-12-12T00:00:00Z",
          })
        );
      }
      if (url.includes("/api/events/search")) {
        return Promise.resolve(
          jsonResponse({
            items: [
              {
                id: 11,
                event_code: "EVT-SOLD",
                name: "Sold Out Gala",
                venue: "Opera House",
                category: "Theater",
                event_datetime: "2027-09-01T19:00:00Z",
                ticket_price: "80.00",
                available_seats: 0,
                created_at: "2026-12-01T00:00:00Z",
                updated_at: "2026-12-01T00:00:00Z",
              },
              {
                id: 12,
                event_code: "EVT-PAST",
                name: "Started Show",
                venue: "Old Club",
                category: "Music",
                event_datetime: "2020-01-01T19:00:00Z",
                ticket_price: "25.00",
                available_seats: 15,
                created_at: "2020-01-01T00:00:00Z",
                updated_at: "2020-01-01T00:00:00Z",
              },
            ],
            total: 2,
            page: 1,
            page_size: 9,
            total_pages: 1,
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
      expect(screen.getByText("Sold Out Gala")).toBeInTheDocument();
    });

    const bookButtons = screen.getAllByRole("button", { name: /sold out|event started|book/i });
    expect(bookButtons).toHaveLength(2);
    bookButtons.forEach((btn) => expect(btn).toBeDisabled());
  });

  it("shows cancellation button only for confirmed upcoming bookings and cancels via API", async () => {
    const user = userEvent.setup();
    let bookingsState = [
      {
        id: 101,
        user_id: 5,
        event_id: 1,
        tickets: 2,
        total_price: "90.00",
        booking_datetime: "2026-12-12T10:00:00Z",
        status: "confirmed",
        event: {
          id: 1,
          event_code: "EVT-UP",
          name: "Upcoming Jazz",
          venue: "Blue Note",
          category: "Music",
          event_datetime: "2027-07-01T20:00:00Z",
        },
      },
      {
        id: 102,
        user_id: 5,
        event_id: 2,
        tickets: 1,
        total_price: "40.00",
        booking_datetime: "2026-12-10T10:00:00Z",
        status: "cancelled",
        event: {
          id: 2,
          event_code: "EVT-CAN",
          name: "Cancelled Expo",
          venue: "Hall 1",
          category: "Tech",
          event_datetime: "2027-08-01T10:00:00Z",
        },
      },
      {
        id: 103,
        user_id: 5,
        event_id: 3,
        tickets: 1,
        total_price: "30.00",
        booking_datetime: "2020-01-01T10:00:00Z",
        status: "confirmed",
        event: {
          id: 3,
          event_code: "EVT-OLD",
          name: "Past Rock Gig",
          venue: "Old Arena",
          category: "Music",
          event_datetime: "2020-05-01T20:00:00Z",
        },
      },
    ];

    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/auth/me")) {
        return Promise.resolve(
          jsonResponse({
            id: 5,
            email: "buyer@example.com",
            role: "user",
            created_at: "2026-12-12T00:00:00Z",
          })
        );
      }
      if (url.endsWith("/api/bookings/me")) {
        return Promise.resolve(jsonResponse(bookingsState));
      }
      if (url.endsWith("/api/bookings/101/cancel") && init?.method === "POST") {
        bookingsState = bookingsState.map((b) =>
          b.id === 101 ? { ...b, status: "cancelled" } : b
        );
        return Promise.resolve(
          jsonResponse({
            id: 101,
            user_id: 5,
            event_id: 1,
            tickets: 2,
            total_price: "90.00",
            booking_datetime: "2026-12-12T10:00:00Z",
            status: "cancelled",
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
      <MemoryRouter initialEntries={["/bookings"]}>
        <App />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("Upcoming Jazz")).toBeInTheDocument();
    });

    // Only 1 booking (101) is confirmed + upcoming -> exactly 1 cancel button
    const cancelButtons = screen.getAllByRole("button", { name: /cancel booking/i });
    expect(cancelButtons).toHaveLength(1);

    await user.click(cancelButtons[0]);

    await waitFor(() => {
      expect(screen.queryByRole("button", { name: /cancel booking/i })).not.toBeInTheDocument();
    });
  });

  it("shows API error alert inside BookingModal when booking fails with 409", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/auth/me")) {
        return Promise.resolve(
          jsonResponse({
            id: 5,
            email: "buyer@example.com",
            role: "user",
            created_at: "2026-12-12T00:00:00Z",
          })
        );
      }
      if (url.endsWith("/api/events/10")) {
        return Promise.resolve(
          jsonResponse({
            id: 10,
            event_code: "EVT-10",
            name: "Indie Concert",
            venue: "Skyline Stage",
            category: "Music",
            event_datetime: "2027-08-10T20:00:00Z",
            ticket_price: "50.00",
            available_seats: 2,
            created_at: "2026-12-01T00:00:00Z",
            updated_at: "2026-12-01T00:00:00Z",
          })
        );
      }
      if (url.endsWith("/api/events/10/book") && init?.method === "POST") {
        return Promise.resolve(jsonResponse({ detail: "Insufficient seats available." }, 409));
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
      <MemoryRouter initialEntries={["/events/10"]}>
        <App />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "Indie Concert" })).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: /book tickets/i }));
    await user.click(screen.getByRole("button", { name: /confirm booking/i }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/insufficient seats available/i);
    });
  });
});
