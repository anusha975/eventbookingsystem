import { apiRequest } from "./apiClient";
import type {
  EventItem,
  EventMutationPayload,
  EventSearchQuery,
  PaginatedEventsResponse,
} from "../types/event";

function buildQueryString(query: EventSearchQuery): string {
  const params = new URLSearchParams();
  Object.entries(query).forEach(([key, value]) => {
    if (value !== undefined && value !== null && String(value).trim() !== "") {
      params.set(key, String(value).trim());
    }
  });
  const encoded = params.toString();
  return encoded ? `?${encoded}` : "";
}

export function searchEvents(
  query: EventSearchQuery,
  signal?: AbortSignal
): Promise<PaginatedEventsResponse> {
  return apiRequest<PaginatedEventsResponse>(
    `/api/events/search${buildQueryString(query)}`,
    { signal, skipAuth: true }
  );
}

export function fetchUpcomingEvents(signal?: AbortSignal): Promise<EventItem[]> {
  return apiRequest<EventItem[]>("/api/events", { signal, skipAuth: true });
}

export function fetchEventById(
  eventId: number | string,
  signal?: AbortSignal
): Promise<EventItem> {
  return apiRequest<EventItem>(`/api/events/${eventId}`, { signal, skipAuth: true });
}

export function createEvent(payload: EventMutationPayload): Promise<EventItem> {
  return apiRequest<EventItem>("/api/events", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateEvent(
  eventId: number,
  payload: EventMutationPayload
): Promise<EventItem> {
  return apiRequest<EventItem>(`/api/events/${eventId}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function deleteEvent(eventId: number): Promise<void> {
  return apiRequest<void>(`/api/events/${eventId}`, {
    method: "DELETE",
  });
}

export function addEventSeats(eventId: number, seats: number): Promise<EventItem> {
  return apiRequest<EventItem>(`/api/events/${eventId}/add-seats`, {
    method: "POST",
    body: JSON.stringify({ seats }),
  });
}
