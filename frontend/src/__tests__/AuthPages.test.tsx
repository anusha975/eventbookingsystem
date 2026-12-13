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

describe("EventHub Auth, Protected Routes & RBAC", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("registers a new user via /api/auth/register and shows confirmation", async () => {
    const user = userEvent.setup();
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/auth/register") && init?.method === "POST") {
        return Promise.resolve(
          jsonResponse(
            {
              id: 1,
              email: "alice@example.com",
              role: "user",
              created_at: "2026-12-12T00:00:00Z",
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
      <MemoryRouter initialEntries={["/register"]}>
        <App />
      </MemoryRouter>
    );

    await user.type(screen.getByLabelText(/email/i), "alice@example.com");
    await user.type(screen.getByLabelText(/^password$/i), "StrongPass123!");
    await user.type(screen.getByLabelText(/confirm password/i), "StrongPass123!");
    await user.click(screen.getByRole("button", { name: /create account/i }));

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /sign in/i })).toBeInTheDocument();
    });
    expect(fetchSpy).toHaveBeenCalledWith(
      expect.stringContaining("/api/auth/register"),
      expect.objectContaining({ method: "POST" })
    );
  });

  it("logs in user, persists JWT, hydrates /api/auth/me, and renders authenticated nav", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/auth/login")) {
        return Promise.resolve(
          jsonResponse({ access_token: "jwt-token-123", token_type: "bearer" })
        );
      }
      if (url.endsWith("/api/auth/me")) {
        return Promise.resolve(
          jsonResponse({
            id: 7,
            email: "member@example.com",
            role: "user",
            created_at: "2026-12-12T00:00:00Z",
          })
        );
      }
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
      <MemoryRouter initialEntries={["/login"]}>
        <App />
      </MemoryRouter>
    );

    await user.type(screen.getByLabelText(/email/i), "member@example.com");
    await user.type(screen.getByLabelText(/password/i), "MemberPass123!");
    await user.click(screen.getByRole("button", { name: /sign in/i }));

    await waitFor(() => {
      expect(localStorage.getItem("eventhub_token")).toBe("jwt-token-123");
      expect(screen.getByText(/member@example\.com/i)).toBeInTheDocument();
    });
    const nav = screen.getByRole("navigation");
    expect(within(nav).getByRole("link", { name: /my bookings/i })).toBeInTheDocument();
    expect(within(nav).queryByRole("link", { name: /admin/i })).not.toBeInTheDocument();

    await user.click(within(nav).getByRole("button", { name: /logout/i }));
    await waitFor(() => {
      expect(localStorage.getItem("eventhub_token")).toBeNull();
      expect(within(nav).queryByRole("link", { name: /my bookings/i })).not.toBeInTheDocument();
    });
  });

  it("displays an alert when login fails with invalid credentials", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/auth/login")) {
        return Promise.resolve(jsonResponse({ detail: "Invalid email or password." }, 401));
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
      <MemoryRouter initialEntries={["/login"]}>
        <App />
      </MemoryRouter>
    );

    await user.type(screen.getByLabelText(/email/i), "bad@example.com");
    await user.type(screen.getByLabelText(/password/i), "WrongPass123!");
    await user.click(screen.getByRole("button", { name: /sign in/i }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/invalid email or password/i);
    });
  });

  it("redirects unauthenticated visitors away from protected /bookings and blocks non-admins from /admin", async () => {
    render(
      <MemoryRouter initialEntries={["/bookings"]}>
        <App />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /sign in/i })).toBeInTheDocument();
    });

    // Now simulate logged-in non-admin trying to visit /admin
    localStorage.setItem("eventhub_token", "user-jwt");
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/auth/me")) {
        return Promise.resolve(
          jsonResponse({
            id: 2,
            email: "regular@example.com",
            role: "user",
            created_at: "2026-12-12T00:00:00Z",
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
  });
});
