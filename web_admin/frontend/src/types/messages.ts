export interface InAppMessage {
  id: number;
  title: string;
  body: string;
  category: 'hit' | 'system' | 'info';
  link: string | null;
  is_read: boolean;
  created_at: string;
  read_at: string | null;
}

export interface MessagesListResponse {
  items: InAppMessage[];
  total: number;
  limit: number;
  offset: number;
}

export interface UnreadCountResponse {
  count: number;
}
