/**
 * API configuration and base URL
 * Use relative path to leverage Vite proxy, or absolute URL if VITE_API_BASE_URL is set
 */
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || '/api/v1';

export const apiConfig = {
  baseURL: API_BASE_URL,
  timeout: 10000,
  headers: {
    'Content-Type': 'application/json',
  },
};
