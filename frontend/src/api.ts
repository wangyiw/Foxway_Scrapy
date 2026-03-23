import axios from 'axios';
import type { BrandsResponse, StatusResponse, ApiResponse } from './types';

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:5000';

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json',
  },
});

export const scraperApi = {
  async getBrands(): Promise<string[]> {
    const response = await api.get<BrandsResponse>('/api/scraper/brands');
    return response.data.brands;
  },

  async startScraping(brands: string[], scrapeAllSku: boolean): Promise<ApiResponse> {
    const response = await api.post<ApiResponse>('/api/scraper/start', {
      brands,
      scrapeAllSku,
      skuFile: scrapeAllSku ? 'md/sku.md' : undefined,
    });
    return response.data;
  },

  async getStatus(): Promise<StatusResponse> {
    const response = await api.get<StatusResponse>('/api/scraper/status');
    return response.data;
  },

  async stopScraping(): Promise<ApiResponse> {
    const response = await api.post<ApiResponse>('/api/scraper/stop');
    return response.data;
  },

  getDownloadUrl(): string {
    return `${API_BASE_URL}/api/scraper/download/xlsx`;
  },
};
