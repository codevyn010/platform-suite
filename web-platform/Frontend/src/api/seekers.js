/**
 * Seekers API functions — all calls go through the central client.
 */
import { postForm, get, put } from './client';

export const uploadCv = (file) => {
  const formData = new FormData();
  formData.append('file', file);
  return postForm('/seekers/upload-cv', formData);
};

export const getRecommendations = () => get('/seekers/recommendations');

export const getUserProfile = () => get('/seekers/profile');

export const updateUserProfile = (profileData) => put('/seekers/profile', profileData);
