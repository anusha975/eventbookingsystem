export type BookingStatus = "confirmed" | "cancelled";

export interface BookingEventSummary {
  id: number;
  event_code: string;
  name: string;
  venue: string;
  category: string;
  event_datetime: string;
}

export interface BookingResponse {
  id: number;
  user_id: number;
  event_id: number;
  tickets: number;
  total_price: string;
  booking_datetime: string;
  status: BookingStatus;
}

export interface BookingDetailResponse extends BookingResponse {
  event: BookingEventSummary;
}

export interface BookingCreatePayload {
  tickets: number;
}
