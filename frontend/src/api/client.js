import axios from 'axios';

const api = axios.create({ baseURL: '/api' });

api.interceptors.response.use(
  res => res,
  err => {
    if (axios.isCancel(err)) return Promise.reject(err);
    if (err.response?.status === 401 && !err.config?.url?.startsWith('/auth/')) {
      window.dispatchEvent(new Event('redledger-session-expired'));
    }
    const detail = err.response?.data?.detail;
    const msg = Array.isArray(detail) ? detail.map(item => item.msg).join('; ') : detail || err.message || 'Request failed';
    return Promise.reject(new Error(msg));
  }
);

export default api;
