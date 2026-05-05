/**
 * Authentication API functions
 */
import api from './client';

export const authApi = {
  /**
   * Register a new user
   */
  register: (userData) => {
    return api.post('/auth/register', userData);
  },

  /**
   * Login user
   */
  login: (credentials) => {
    return api.post('/auth/login', credentials);
  },

  /**
   * Get current user info
   */
  getCurrentUser: () => {
    return api.get('/auth/me');
  },
};
