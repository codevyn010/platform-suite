/**
 * Admin API functions — all calls go through the central client.
 */
import { get, put, del } from './client';

export const getAdminStats = () => get('/admin/stats');

export const listUsers = ({ skip = 0, limit = 50, role, search } = {}) => {
  const params = new URLSearchParams({ skip, limit });
  if (role && role !== 'all') params.append('role', role);
  if (search) params.append('search', search);
  return get(`/admin/users?${params}`);
};

export const getUserDetail = (userId) => get(`/admin/users/${userId}`);

export const updateUserRole = (userId, newRole) =>
  put(`/admin/users/${userId}/role`, { role: newRole });

export const deleteUser = (userId) => del(`/admin/users/${userId}`);

export const listJobs = ({ skip = 0, limit = 50, search, location } = {}) => {
  const params = new URLSearchParams({ skip, limit });
  if (search) params.append('search', search);
  if (location && location !== 'all') params.append('location', location);
  return get(`/admin/jobs?${params}`);
};

export const deleteJob = (jobId) => del(`/admin/jobs/${jobId}`);
