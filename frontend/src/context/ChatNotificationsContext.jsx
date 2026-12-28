import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { useEngagement } from './EngagementContext';
import api from '../api/client';

const ChatNotificationsContext = createContext(null);

export function ChatNotificationsProvider({ children }) {
  const { pathname } = useLocation();
  const { current } = useEngagement();
  const engagementId = String(pathname.match(/^\/e\/(\d+)(?:\/|$)/)?.[1] || current?.id || '');
  const scopeRef = useRef(engagementId);
  scopeRef.current = engagementId;
  const version = useRef(0);
  const acknowledged = useRef(new Map());
  const pending = useRef(new Set());
  const [state, setState] = useState({ scope: '', threads: [], loading: true, error: '' });

  const setThreads = useCallback(value => {
    if (scopeRef.current !== engagementId) return;
    version.current += 1;
    setState(previous => ({ ...previous, scope: engagementId,
      threads: typeof value === 'function' ? value(previous.scope === engagementId ? previous.threads : []) : value }));
  }, [engagementId]);

  const refresh = useCallback(async () => {
    if (!engagementId) return;
    const requestVersion = version.current;
    try {
      const { data } = await api.get(`/chat/engagement/${engagementId}/threads`);
      if (scopeRef.current !== engagementId || version.current !== requestVersion) return;
      setState({ scope: engagementId, threads: data, loading: false, error: '' });
    } catch {
      if (scopeRef.current === engagementId && version.current === requestVersion) {
        setState(previous => ({ ...previous, scope: engagementId, loading: false,
          error: previous.scope === engagementId && previous.threads.length
            ? previous.error : 'Conversations could not be loaded. Retry before sending.' }));
      }
    }
  }, [engagementId]);

  useEffect(() => {
    let cancelled = false;
    let timer;
    version.current += 1;
    setState({ scope: engagementId, threads: [], loading: Boolean(engagementId), error: '' });
    const poll = async () => {
      await refresh();
      if (!cancelled) timer = setTimeout(poll, 3000);
    };
    if (engagementId) poll();
    return () => { cancelled = true; clearTimeout(timer); };
  }, [engagementId, refresh]);

  const markRead = useCallback(async (threadId, messageId) => {
    if (!engagementId || !Number.isInteger(messageId) || messageId < 1) return;
    const key = `${engagementId}:${threadId}`;
    if ((acknowledged.current.get(key) || 0) >= messageId || pending.current.has(key)) return;
    pending.current.add(key);
    try {
      const { data } = await api.post(`/chat/engagement/${engagementId}/threads/${threadId}/read`, { message_id: messageId });
      acknowledged.current.set(key, Math.max(messageId, acknowledged.current.get(key) || 0));
      if (scopeRef.current === engagementId) {
        version.current += 1;
        setState(previous => previous.scope === engagementId
          ? { ...previous, threads: previous.threads.map(thread => thread.id === threadId ? data : thread) }
          : previous);
      }
    } catch { /* Retain unread indicators; the next visible history update retries. */ }
    finally { pending.current.delete(key); }
  }, [engagementId]);

  const active = state.scope === engagementId ? state : { threads: [], loading: Boolean(engagementId), error: '' };
  const unreadCount = active.threads.reduce((count, thread) => count + (thread.unread_count || 0), 0);
  return <ChatNotificationsContext.Provider value={{ engagementId, threads: active.threads,
    loading: active.loading, error: active.error, unreadCount, setThreads, refresh, markRead }}>
    {children}
  </ChatNotificationsContext.Provider>;
}

export const useChatNotifications = () => useContext(ChatNotificationsContext);
