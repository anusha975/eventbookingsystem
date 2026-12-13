import { render, screen, waitFor, within } from "@testing-library/react";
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

describe("EventHub Admin Dashboard & Permissions", () => {
  beforeEach(() => {
    localStorage.setItem("eventhub_token", "valid-admin-token");
  });

  afterEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it("allows admins to create, edit, add seats, confirm delete, refresh list, and show notifications", async () => {
    const user = userEvent.setup();
    let eventsList = [
      {
        id: 21,
        event_code: "EVT-ADM-1",
        name: "Initial Conf",
        venue: "Hall A",
        category: "Technology",
        event_datetime: "2027-07-15T10:00:00Z",
        ticket_price: "60.00",
        available_seats: 25,
        created_at: "2026-12-01T00:00:00Z",
        updated_at: "2026-12-01T00:00:00Z",
      },
    ];

    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/auth/me")) {
        return Promise.resolve(
          jsonResponse({
            id: 1,
            email: "admin@eventhub.test",
            role: "admin",
            created_at: "2026-12-01T00:00:00Z",
          })
        );
      }
      if (url.endsWith("/api/events") && (!init?.method || init.method === "GET")) {
        return Promise.resolve(jsonResponse(eventsList));
      }
      if (url.endsWith("/api/events") && init?.method === "POST") {
        const created = {
          id: 22,
          event_code: "EVT-NEW-22",
          name: "AI World",
          venue: "Expo Center",
          category: "Technology",
          event_datetime: "2027-10-10T12:00:00Z",
          ticket_price: "95.00",
          available_seats: 100,
          created_at: "2026-12-12T00:00:00Z",
          updated_at: "2026-12-12T00:00:00Z",
        };
        eventsList = [...eventsList, created];
        return Promise.resolve(jsonResponse(created, 201));
      }
      if (url.endsWith("/api/events/21/add-seats") && init?.method === "POST") {
        eventsList = eventsList.map((e) =>
          e.id === 21 ? { ...e, available_seats: e.available_seats + 50 } : e
        );
        return Promise.resolve(jsonResponse(eventsList.find((e) => e.id === 21)));
      }
      if (url.endsWith("/api/events/21") && init?.method === "PUT") {
        const body = JSON.parse(String(init.body));
        eventsList = eventsList.map((e) => (e.id === 21 ? { ...e, ...body } : e));
        return Promise.resolve(jsonResponse(eventsList.find((e) => e.id === 21)));
      }
      if (url.endsWith("/api/events/21") && init?.method === "DELETE") {
        eventsList = eventsList.filter((e) => e.id !== 21);
        return Promise.resolve(new Response(null, { status: 204 }));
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
      <MemoryRouter initialEntries={["/admin"]}>
        <App />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("Initial Conf")).toBeInTheDocument();
    });

    // Add 50 seats -> success notification + refreshed list
    await user.type(screen.getByLabelText(/add seats for EVT-ADM-1/i), "50");
    await user.click(screen.getByRole("button", { name: /add seats/i }));

    await waitFor(() => {
      expect(screen.getByText(/75 seats/i)).toBeInTheDocument();
      expect(screen.getByRole("status")).toHaveTextContent(/added 50 seats/i);
    });

    // Create new event -> success notification
    await user.type(screen.getByLabelText(/event code/i), "EVT-NEW-22");
    await user.type(screen.getByLabelText(/event name/i), "AI World");
    await user.type(screen.getByLabelText(/venue/i), "Expo Center");
    await user.type(screen.getByLabelText(/category/i), "Technology");
    await user.type(screen.getByLabelText(/date & time/i), "2027-10-10T12:00");
    await user.type(screen.getByLabelText(/ticket price/i), "95.00");
    await user.type(screen.getByLabelText(/available seats/i), "100");
    await user.click(screen.getByRole("button", { name: /create event/i }));

    await waitFor(() => {
      expect(screen.getByText("AI World")).toBeInTheDocument();
      expect(screen.getByRole("status")).toHaveTextContent(/created/i);
    });

    // Edit initial event -> success notification
    await user.click(screen.getAllByRole("button", { name: /^edit$/i })[0]);
    const nameInput = screen.getByLabelText(/event name/i);
    await user.clear(nameInput);
    await user.type(nameInput, "Updated Conf");
    await user.click(screen.getByRole("button", { name: /save changes/i }));

    await waitFor(() => {
      expect(screen.getByText("Updated Conf")).toBeInTheDocument();
      expect(screen.getByRole("status")).toHaveTextContent(/updated/i);
    });

    // Clicking Delete opens confirmation dialog (does NOT immediately delete)
    await user.click(screen.getAllByRole("button", { name: /^delete$/i })[0]);
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText(/Updated Conf/i)).toBeInTheDocument();
    expect(fetchSpy).not.toHaveBeenCalledWith(
      expect.stringContaining("/api/events/21"),
      expect.objectContaining({ method: "DELETE" })
    );

    // Cancel confirmation keeps event intact
    await user.click(within(dialog).getByRole("button", { name: /cancel/i }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByText("Updated Conf")).toBeInTheDocument();

    // Confirm Delete calls DELETE and refreshes listing
    await user.click(screen.getAllByRole("button", { name: /^delete$/i })[0]);
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: /confirm delete/i }));

    await waitFor(() => {
      expect(screen.queryByText("Updated Conf")).not.toBeInTheDocument();
      expect(screen.getByRole("status")).toHaveTextContent(/deleted/i);
    });

    // Verify GET /api/events was called repeatedly to refresh listing after mutations
    const getEventsCalls = fetchSpy.mock.calls.filter(([arg, init]) => {
      const url = typeof arg === "string" ? arg : arg.toString();
      return url.endsWith("/api/events") && (!init?.method || init.method === "GET");
    });
    expect(getEventsCalls.length).toBeGreaterThanOrEqual(5);
  });

  it("validates invalid admin inputs client-side and surfaces backend errors", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/auth/me")) {
        return Promise.resolve(
          jsonResponse({
            id: 1,
            email: "admin@eventhub.test",
            role: "admin",
            created_at: "2026-12-01T00:00:00Z",
          })
        );
      }
      if (url.endsWith("/api/events") && (!init?.method || init.method === "GET")) {
        return Promise.resolve(
          jsonResponse([
            {
              id: 21,
              event_code: "EVT-BOOKED",
              name: "Booked Conf",
              venue: "Hall A",
              category: "Technology",
              event_datetime: "2027-07-15T10:00:00Z",
              ticket_price: "60.00",
              available_seats: 25,
              created_at: "2026-12-01T00:00:00Z",
              updated_at: "2026-12-01T00:00:00Z",
            },
          ])
        );
      }
      if (url.endsWith("/api/events/21") && init?.method === "DELETE") {
        return Promise.resolve(
          jsonResponse({ detail: "Cannot delete event with existing bookings." }, 409)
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
      <MemoryRouter initialEntries={["/admin"]}>
        <App />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("Booked Conf")).toBeInTheDocument();
    });

    // Client-side validation rejects past date before calling POST /api/events
    await user.type(screen.getByLabelText(/event code/i), "EVT-PAST-UI");
    await user.type(screen.getByLabelText(/event name/i), "Past UI");
    await user.type(screen.getByLabelText(/venue/i), "Hall");
    await user.type(screen.getByLabelText(/category/i), "Tech");
    await user.type(screen.getByLabelText(/date & time/i), "2020-01-01T10:00");
    await user.type(screen.getByLabelText(/ticket price/i), "10.00");
    await user.type(screen.getByLabelText(/available seats/i), "10");
    await user.click(screen.getByRole("button", { name: /create event/i }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/future/i);
    });

    // Server 409 error shown after confirming delete of booked event
    await user.click(screen.getByRole("button", { name: /^delete$/i }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: /confirm delete/i }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/existing bookings/i);
    });
  });

  it("hides admin navigation and blocks admin operations from normal users", async () => {
    localStorage.setItem("eventhub_token", "regular-user-token");
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/auth/me")) {
        return Promise.resolve(
          jsonResponse({
            id: 9,
            email: "normal@eventhub.test",
            role: "user",
            created_at: "2026-12-01T00:00:00Z",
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
      <MemoryRouter initialEntries={["/admin"]}>
        <App />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/admin access required/i)).toBeInTheDocument();
    });

    const nav = screen.getByRole("navigation");
    expect(within(nav).queryByRole("link", { name: /admin/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /create event/i })).not.toBeInTheDocument();
    expect(fetchSpy).not.toHaveBeenCalledWith(
      expect.stringContaining("/api/events"),
      expect.anything()
    );
  });
});
