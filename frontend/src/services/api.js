import axios from 'axios';

const API_BASE =
  import.meta.env.VITE_API_BASE_URL ||
  import.meta.env.VITE_API_BASE ||
  (import.meta.env.PROD ? '/api' : 'http://localhost:5000/api');

const api = axios.create({
  baseURL: API_BASE,
  headers: { 'Content-Type': 'application/json' },
});

function aliasIds(payload) {
  if (!payload || typeof payload !== 'object') return payload;
  if (Array.isArray(payload)) return payload.map(aliasIds);

  if (payload.id !== undefined && payload._id === undefined) {
    payload._id = payload.id;
  }
  if (payload.name !== undefined && payload._id === undefined) {
    payload._id = payload.name;
  }
  for (const key of Object.keys(payload)) {
    if (payload[key] && typeof payload[key] === 'object') {
      aliasIds(payload[key]);
    }
  }
  return payload;
}

// Attach token to every request
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('nagriksetu_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  if (typeof FormData !== 'undefined' && config.data instanceof FormData) {
    if (typeof config.headers.delete === 'function') {
      config.headers.delete('Content-Type');
    } else {
      delete config.headers['Content-Type'];
    }
  }
  return config;
});

// Normalize IDs and handle 401 responses
api.interceptors.response.use(
  (response) => {
    if (response?.data) {
      aliasIds(response.data);
    }
    return response;
  },
  (error) => {
    if (error.response?.data?.message && !error.response.data.error) {
      error.response.data.error = error.response.data.message;
    }
    if (error.response?.status === 401) {
      localStorage.removeItem('nagriksetu_token');
      localStorage.removeItem('nagriksetu_user');
      if (window.location.pathname !== '/auth') {
        window.location.href = '/auth';
      }
    }
    return Promise.reject(error);
  }
);

// Auth APIs
export const authAPI = {
  register: (data) => api.post('/auth/register', data),
  login: (data) => api.post('/auth/login', data),
  getMe: () => api.get('/auth/me'),
};

// Grievance APIs
export const grievanceAPI = {
  create: (data) => api.post('/grievances', data),
  getAll: (params) => api.get('/grievances', { params }),
  getById: (id) => api.get(`/grievances/${id}`),
  track: (trackingId) => api.get(`/grievances/track/${encodeURIComponent(trackingId)}`),
  updateStatus: (id, data) => api.patch(`/grievances/${id}/status`, data),
  uploadResolutionProof: (id, data) => api.post(`/grievances/${id}/resolution-proof`, data),
  assign: (id, data) => api.patch(`/grievances/${id}/assign`, data),
  submitFeedback: (id, data) => api.post(`/grievances/${id}/feedback`, data),
  escalate: (id, data) => api.patch(`/grievances/${id}/escalate`, data),
  reopen: (id, data) => api.patch(`/grievances/${id}/reopen`, data),
  getStats: () => api.get('/grievances/stats'),
};

// AI APIs
export const aiAPI = {
  classify: (data) => api.post('/ai/classify', data),
  checkDuplicate: (data) => api.post('/ai/check-duplicate', data),
  draftComplaint: (data) => api.post('/ai/draft-complaint', data),
  generateResponse: (data) =>
    api.post('/ai/authority-report', data).then((res) => ({
      ...res,
      data: { ...res.data, draft: res.data.report },
    })),
  chat: (data) => api.post('/ai/chat', data),
};

export const taxonomyAPI = {
  getAll: () => Promise.resolve({ data: { categories: [], total: 0 } }),
  getById: () => Promise.resolve({ data: { category: null } }),
  create: () => Promise.reject(new Error('Taxonomy studio is disabled in MVP')),
  update: () => Promise.reject(new Error('Taxonomy studio is disabled in MVP')),
  toggle: () => Promise.reject(new Error('Taxonomy studio is disabled in MVP')),
  remove: () => Promise.reject(new Error('Taxonomy studio is disabled in MVP')),
};

export default api;
