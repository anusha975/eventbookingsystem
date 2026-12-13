import { apiRequest } from "./apiClient";
import type {
  BookingCreatePayload,
  BookingDetailResponse,
  BookingResponse,
} from "../types/booking";

export function bookEventTickets(
  eventId: number,
  payload: BookingCreatePayload
): Promise<BookingResponse> {
  return apiRequest<BookingResponse>(`/api/events/${eventId}/book`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchMyBookings(signal?: AbortSignal): Promise<BookingDetailResponse[]> {
  return apiRequest<BookingDetailResponse[]>("/api/bookings/me", { signal });
}

export function cancelBooking(bookingId: number): Promise<BookingResponse> {
  return apiRequest<BookingResponse>(`/api/bookings/${bookingId}/cancel`, {
    method: "POST",
  });
}
