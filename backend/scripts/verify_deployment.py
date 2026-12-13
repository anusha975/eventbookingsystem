"""Post-deployment smoke verification script for live EventHub deployments."""

import argparse
import sys
import uuid
from datetime import UTC, datetime, timedelta

import httpx


def verify_deployment(
    *,
    backend_url: str,
    frontend_url: str,
    admin_email: str | None = None,
    admin_password: str | None = None,
) -> None:
    base = backend_url.rstrip("/")
    fe = frontend_url.rstrip("/")
    unique = uuid.uuid4().hex[:8]
    user_email = f"smoke.{unique}@example.com"
    user_password = f"SmokePass!{unique}"

    with httpx.Client(timeout=20.0) as client:
        # 1. Frontend reachable
        fe_resp = client.get(fe)
        assert fe_resp.status_code == 200, f"Frontend check failed: {fe_resp.status_code}"

        # 2. Backend health & CORS check
        health = client.get(f"{base}/health", headers={"Origin": fe})
        assert health.status_code == 200, f"Health check failed: {health.text}"
        health_json = health.json()
        assert health_json["status"] == "ok", f"Unexpected health status: {health_json}"
        assert health_json["database"] == "connected", f"DB not connected: {health_json}"
        assert health.headers.get("access-control-allow-origin") == fe, (
            "CORS header mismatch for frontend origin"
        )

        # 3. User registration & login
        reg = client.post(
            f"{base}/api/auth/register",
            json={"email": user_email, "password": user_password},
        )
        assert reg.status_code == 201, f"Registration failed: {reg.text}"

        login = client.post(
            f"{base}/api/auth/login",
            json={"email": user_email, "password": user_password},
        )
        assert login.status_code == 200, f"Login failed: {login.text}"
        user_hdrs = {"Authorization": f"Bearer {login.json()['access_token']}"}

        # 4. Event listing & search
        events_resp = client.get(f"{base}/api/events")
        assert events_resp.status_code == 200, f"Event listing failed: {events_resp.text}"
        search_resp = client.get(f"{base}/api/events/search")
        assert search_resp.status_code == 200, f"Event search failed: {search_resp.text}"

        # 5. Optional admin event creation + booking + cancellation
        target_event_id: int | None = None
        if admin_email and admin_password:
            admin_login = client.post(
                f"{base}/api/auth/login",
                json={"email": admin_email, "password": admin_password},
            )
            assert admin_login.status_code == 200, f"Admin login failed: {admin_login.text}"
            admin_hdrs = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}
            created = client.post(
                f"{base}/api/events",
                json={
                    "event_code": f"SMOKE-{unique.upper()}",
                    "name": f"Smoke Verification {unique}",
                    "venue": "Cloud Arena",
                    "category": "Technology",
                    "event_datetime": (datetime.now(UTC) + timedelta(days=7)).isoformat(),
                    "ticket_price": "25.00",
                    "available_seats": 10,
                },
                headers=admin_hdrs,
            )
            assert created.status_code == 201, f"Admin event create failed: {created.text}"
            target_event_id = created.json()["id"]
        else:
            upcoming = [e for e in events_resp.json() if e["available_seats"] >= 1]
            if upcoming:
                target_event_id = upcoming[0]["id"]

        if target_event_id is not None:
            booked = client.post(
                f"{base}/api/events/{target_event_id}/book",
                json={"tickets": 1},
                headers=user_hdrs,
            )
            assert booked.status_code == 201, f"Booking failed: {booked.text}"
            booking_id = booked.json()["id"]

            history = client.get(f"{base}/api/bookings/me", headers=user_hdrs)
            assert history.status_code == 200 and any(b["id"] == booking_id for b in history.json())

            cancelled = client.post(f"{base}/api/bookings/{booking_id}/cancel", headers=user_hdrs)
            assert cancelled.status_code == 200
            assert cancelled.json()["status"] == "cancelled"

        print("Live deployment smoke verification passed.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify deployed EventHub backend & frontend")
    parser.add_argument("--backend-url", required=True)
    parser.add_argument("--frontend-url", required=True)
    parser.add_argument("--admin-email")
    parser.add_argument("--admin-password")
    args = parser.parse_args()

    verify_deployment(
        backend_url=args.backend_url,
        frontend_url=args.frontend_url,
        admin_email=args.admin_email,
        admin_password=args.admin_password,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
