/**
 * Centralized API client for making fetch calls
 */
import { apiConfig } from './config';

/**
 * Get authentication token from storage
 */
const getAuthToken = () => {
  return localStorage.getItem('authToken');
};

/**
 * Create headers with authentication if token exists
 */
const createHeaders = (customHeaders = {}) => {
  const headers = {
    ...apiConfig.headers,
    ...customHeaders,
  };

  const token = getAuthToken();
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  return headers;
};

/**
 * Handle API response
 */
const handleResponse = async (response) => {
  if (!response.ok) {
    let errorMessage = response.statusText || 'An error occurred';
    
    try {
      const errorData = await response.json();
      errorMessage = errorData.detail || errorData.message || errorMessage;
    } catch {
      // If response is not JSON, use status text
    }
    
    throw new Error(errorMessage);
  }

  // Handle 204 No Content
  if (response.status === 204) {
    return null;
  }

  return response.json();
};

/**
 * Base fetch wrapper
 */
const apiFetch = async (endpoint, options = {}) => {
  const url = `${apiConfig.baseURL}${endpoint}`;
  const config = {
    ...options,
    headers: createHeaders(options.headers),
  };

  try {
    const response = await fetch(url, config);
    return await handleResponse(response);
  } catch (error) {
    // Handle network errors
    if (error.name === 'TypeError' && (error.message.includes('fetch') || error.message.includes('Failed to fetch'))) {
      console.error('Network Error - Is the backend server running?', error);
      console.error('Attempted URL:', url);
      throw new Error(`Cannot connect to server at ${url}. Please make sure the backend is running on http://localhost:8000`);
    }
    
    // Re-throw other errors (including our custom Error from handleResponse)
    console.error('API Error:', error);
    throw error;
  }
};

/**
 * GET request
 */
export const get = (endpoint, options = {}) => {
  return apiFetch(endpoint, {
    ...options,
    method: 'GET',
  });
};

/**
 * POST request (JSON body)
 */
export const post = (endpoint, data, options = {}) => {
  return apiFetch(endpoint, {
    ...options,
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...options.headers,
    },
    body: JSON.stringify(data),
  });
};

/**
 * POST request (FormData body — Content-Type is set automatically by the browser)
 */
export const postForm = (endpoint, formData, options = {}) => {
  const token = getAuthToken();
  const headers = { ...options.headers };
  if (token) headers.Authorization = `Bearer ${token}`;

  const url = `${apiConfig.baseURL}${endpoint}`;
  return fetch(url, { method: 'POST', headers, body: formData }).then(handleResponse);
};

/**
 * PUT request
 */
export const put = (endpoint, data, options = {}) => {
  return apiFetch(endpoint, {
    ...options,
    method: 'PUT',
    body: JSON.stringify(data),
  });
};

/**
 * PATCH request
 */
export const patch = (endpoint, data, options = {}) => {
  return apiFetch(endpoint, {
    ...options,
    method: 'PATCH',
    body: JSON.stringify(data),
  });
};

/**
 * DELETE request
 */
export const del = (endpoint, options = {}) => {
  return apiFetch(endpoint, {
    ...options,
    method: 'DELETE',
  });
};

export default {
  get,
  post,
  postForm,
  put,
  patch,
  delete: del,
};
