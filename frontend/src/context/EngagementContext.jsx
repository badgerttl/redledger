import { createContext, useContext, useState, useEffect, useCallback, useRef } from 'react';
import { useLocation } from 'react-router-dom';
import api from '../api/client';

const EngagementContext = createContext(null);

export function EngagementProvider({ children }) {
  const [engagements, setEngagements] = useState([]);
  const [current, setCurrent] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const selection = useRef(0);
  const location = useLocation();
  const refresh = useCallback(async () => {
    setError('');
    try {
      const { data } = await api.get('/engagements');
      const sorted = [...data].sort((a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: 'base' }));
      setEngagements(sorted);
      setCurrent(previous => previous ? sorted.find(e => e.id === previous.id) || null : null);
    } catch (err) { setError(err.message); }
    finally { setLoading(false); }
  }, []);
  const selectEngagement = useCallback(async (id) => {
    const request = ++selection.current;
    setCurrent(previous => previous?.id === Number(id) ? previous : null);
    try {
      const { data } = await api.get(`/engagements/${id}`);
      if (request === selection.current) { setCurrent(data); setError(''); }
    } catch (err) { if (request === selection.current) { setCurrent(null); setError(err.message); } }
  }, []);
  useEffect(() => { refresh(); }, [refresh]);
  useEffect(() => {
    const id = location.pathname.match(/^\/e\/(\d+)(?:\/|$)/)?.[1];
    if (id) selectEngagement(id);
    else if (location.pathname === '/') { selection.current++; setCurrent(null); }
    return () => { selection.current++; };
  }, [location.pathname, selectEngagement]);
  return <EngagementContext.Provider value={{ engagements, current, loading, error, refresh, selectEngagement, setCurrent }}>{children}</EngagementContext.Provider>;
}
export const useEngagement = () => useContext(EngagementContext);
