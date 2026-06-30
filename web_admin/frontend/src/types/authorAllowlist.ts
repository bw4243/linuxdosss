export interface AuthorAllowlistEntry {
  id: number;
  username: string;
  username_normalized: string;
  user_id: number;
  enabled: boolean;
  note: string;
  created_at: string;
  updated_at: string;
  last_verified_at: string;
}

export interface AuthorAllowlistResolveBody {
  username?: string;
  user_id?: number;
}

export interface AuthorAllowlistCreateBody extends AuthorAllowlistResolveBody {
  enabled: boolean;
  note: string;
}

export interface AuthorAllowlistUpdateBody {
  username?: string;
  user_id?: number;
  enabled?: boolean;
  note?: string;
}

export interface AuthorAllowlistResolveResponse {
  username: string;
  user_id: number;
  verified_at: string;
}
