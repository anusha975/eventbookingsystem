export type EventSortField = "event_datetime" | "ticket_price" | "name" | "available_seats";
export type SortOrder = "asc" | "desc";

export interface EventItem {
  id: number;
  event_code: string;
  name: string;
  venue: string;
  category: string;
  event_datetime: string;
  ticket_price: string;
  available_seats: number;
  created_at: string;
  updated_at: string;
}

export interface EventMutationPayload {
  event_code: string;
  name: string;
  venue: string;
  category: string;
  event_datetime: string;
  ticket_price: string;
  available_seats: number;
}

export interface EventSearchQuery {
  name?: string;
  venue?: string;
  category?: string;
  start_date?: string;
  end_date?: string;
  min_price?: string;
  max_price?: string;
  sort_by?: EventSortField;
  sort_order?: SortOrder;
  page?: number;
  page_size?: number;
}

export interface PaginatedEventsResponse {
  items: EventItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}
