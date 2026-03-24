export interface ScraperStatus {
  running: boolean;
  progress: number;
  total: number;
  current_brand: string;
  message: string;
  error: string | null;
  completed: boolean;
  found: number;
  skipped: number;
}

export interface ApiResponse<T = unknown> {
  success: boolean;
  message?: string;
  error?: string;
  data?: T;
}

export interface BrandsResponse {
  success: boolean;
  brands: string[];
}

export interface StatusResponse {
  success: boolean;
  status: ScraperStatus;
}
