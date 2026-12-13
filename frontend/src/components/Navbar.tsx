import { useState } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

function navLinkClass({ isActive }: { isActive: boolean }) {
  return `rounded-lg px-3 py-2 text-sm font-medium transition ${
    isActive
      ? "bg-indigo-500/15 text-indigo-300"
      : "text-slate-300 hover:bg-slate-800/70 hover:text-white"
  }`;
}

export function Navbar() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false);

  const handleLogout = () => {
    logout();
    setMenuOpen(false);
    navigate("/");
  };

  return (
    <header className="sticky top-0 z-40 border-b border-slate-800/80 bg-slate-950/90 backdrop-blur">
      <nav
        aria-label="Main navigation"
        className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3 sm:px-6"
      >
        <Link to="/" className="flex items-center gap-2.5 text-lg font-bold tracking-tight text-white">
          <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-500 text-sm font-extrabold text-white shadow-sm shadow-indigo-500/40">
            EH
          </span>
          <span>EventHub</span>
        </Link>

        <button
          type="button"
          onClick={() => setMenuOpen((prev) => !prev)}
          aria-expanded={menuOpen}
          aria-label="Toggle navigation menu"
          className="rounded-lg border border-slate-800 p-2 text-slate-300 hover:text-white md:hidden"
        >
          <span className="text-xs font-semibold">{menuOpen ? "Close" : "Menu"}</span>
        </button>

        <div className="hidden items-center gap-2 md:flex">
          <NavLink to="/" end className={navLinkClass}>
            Events
          </NavLink>
          {user && (
            <NavLink to="/bookings" className={navLinkClass}>
              My Bookings
            </NavLink>
          )}
          {user?.role === "admin" && (
            <NavLink to="/admin" className={navLinkClass}>
              Admin Dashboard
            </NavLink>
          )}
        </div>

        <div className="hidden items-center gap-3 md:flex">
          {user ? (
            <>
              <span className="rounded-full border border-slate-800 bg-slate-900 px-3 py-1 text-xs text-slate-300">
                {user.email}{" "}
                <span className="ml-1 font-semibold uppercase text-indigo-300">
                  {user.role}
                </span>
              </span>
              <button
                type="button"
                onClick={handleLogout}
                className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-semibold text-slate-200 transition hover:border-slate-500 hover:text-white"
              >
                Logout
              </button>
            </>
          ) : (
            <>
              <Link
                to="/login"
                className="rounded-lg px-3 py-1.5 text-sm font-medium text-slate-300 transition hover:text-white"
              >
                Login
              </Link>
              <Link
                to="/register"
                className="rounded-lg bg-indigo-500 px-3.5 py-1.5 text-sm font-semibold text-white transition hover:bg-indigo-400"
              >
                Register
              </Link>
            </>
          )}
        </div>
      </nav>

      {menuOpen && (
        <div className="border-t border-slate-800 bg-slate-950 px-4 py-3 md:hidden">
          <div className="flex flex-col gap-2">
            <NavLink to="/" end className={navLinkClass} onClick={() => setMenuOpen(false)}>
              Events
            </NavLink>
            {user && (
              <NavLink
                to="/bookings"
                className={navLinkClass}
                onClick={() => setMenuOpen(false)}
              >
                My Bookings
              </NavLink>
            )}
            {user?.role === "admin" && (
              <NavLink
                to="/admin"
                className={navLinkClass}
                onClick={() => setMenuOpen(false)}
              >
                Admin Dashboard
              </NavLink>
            )}
            <div className="mt-2 border-t border-slate-800 pt-2">
              {user ? (
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate text-xs text-slate-400">{user.email}</span>
                  <button
                    type="button"
                    onClick={handleLogout}
                    className="rounded-lg border border-slate-700 px-3 py-1 text-xs font-semibold text-slate-200"
                  >
                    Logout
                  </button>
                </div>
              ) : (
                <div className="flex gap-2">
                  <Link
                    to="/login"
                    onClick={() => setMenuOpen(false)}
                    className="flex-1 rounded-lg border border-slate-700 py-2 text-center text-sm font-medium text-slate-200"
                  >
                    Login
                  </Link>
                  <Link
                    to="/register"
                    onClick={() => setMenuOpen(false)}
                    className="flex-1 rounded-lg bg-indigo-500 py-2 text-center text-sm font-semibold text-white"
                  >
                    Register
                  </Link>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </header>
  );
}
