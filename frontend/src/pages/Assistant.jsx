import { useState, useEffect, useLayoutEffect, useRef, useCallback, useMemo } from 'react';
import { NavLink, useParams, useSearchParams } from 'react-router-dom';
import clsx from 'clsx';
import api from '../api/client';
import toast from 'react-hot-toast';
import { MessageSquare, Send, Trash2, RefreshCw, Settings, Square, StickyNote, Plus, Pencil } from 'lucide-react';
import ConfirmDialog from '../components/ConfirmDialog';
import MarkdownViewer from '../components/MarkdownViewer';
import AssistantAddNoteToAssetModal from '../components/AssistantAddNoteToAssetModal';
import ContextUsageDonut from '../components/ContextUsageDonut';
import {
  estimateChatTokens,
  getEffectiveAssistantContextLimit,
  pruneMessagesToFit,
} from '../assistant/contextUsage';
import { parseSseLines } from '../assistant/sseUtils';
import { ASSISTANT_MODEL_STORAGE_KEY } from '../assistant/storageKeys';
import { useEngagement } from '../context/EngagementContext';
import { useSettings } from '../context/SettingsContext';

function ThinkingIndicator() {
  return (
    <span className="inline-flex items-center gap-1 py-0.5" role="status" aria-label="Thinking">
      <span className="assistant-thinking-dot" />
      <span className="assistant-thinking-dot" />
      <span className="assistant-thinking-dot" />
    </span>
  );
}

import { markdownFromSelection, selectionFullyInside } from '../assistant/selectionUtils';

/** Pixels from bottom of the chat panel to count as “at bottom” for follow-stream behavior. */
const CHAT_BOTTOM_THRESHOLD_PX = 80;

function isChatNearBottom(el) {
  if (!el) return true;
  const { scrollTop, scrollHeight, clientHeight } = el;
  return scrollHeight - scrollTop - clientHeight <= CHAT_BOTTOM_THRESHOLD_PX;
}

export default function Assistant() {
  const { id: engagementId } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const threadId = searchParams.get('chat') || '';
  const threadRoot = `/chat/engagement/${engagementId}/threads`;
  const [threads, setThreads] = useState([]);
  const [threadsLoading, setThreadsLoading] = useState(true);
  const [threadsError, setThreadsError] = useState('');
  const [threadBusy, setThreadBusy] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [renaming, setRenaming] = useState(false);
  const [titleInput, setTitleInput] = useState('');
  const drafts = useRef({});
  const activeKey = `${engagementId}:${threadId}`;
  const activeKeyRef = useRef(activeKey);
  activeKeyRef.current = activeKey;
  const activeThread = threads.find(thread => thread.id === threadId);
  const selectThread = (id, replace = false) => {
    setSearchParams(previous => {
      const next = new URLSearchParams(previous);
      if (id) next.set('chat', id); else next.delete('chat');
      return next;
    }, { replace });
  };
  const { current, selectEngagement } = useEngagement();
  const { settings } = useSettings();

  const [models, setModels] = useState([]);
  const model = settings.assistant_model || localStorage.getItem(ASSISTANT_MODEL_STORAGE_KEY) || '';
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [historyError, setHistoryError] = useState('');
  const [historyLoading, setHistoryLoading] = useState(true);
  const [historyReload, setHistoryReload] = useState(0);
  const [modelsLoading, setModelsLoading] = useState(true);
  const scrollContainerRef = useRef(null);
  const chatAbortRef = useRef(null);
  /** When true, new tokens scroll the panel to the bottom; user scrolling up clears until they return to the bottom. */
  const stickToBottomRef = useRef(true);
  const [noteSelectionUi, setNoteSelectionUi] = useState(null);
  const [noteModal, setNoteModal] = useState({ open: false, body: '' });

  /** Instant jump to bottom — no smooth scroll (avoids animating when re-opening Assistant). */
  const scrollChatToBottom = () => {
    const el = scrollContainerRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  };

  const syncStickToBottomFromScroll = useCallback(() => {
    stickToBottomRef.current = isChatNearBottom(scrollContainerRef.current);
  }, []);

  useEffect(() => {
    if (!engagementId) return;
    selectEngagement(engagementId);
  }, [engagementId, selectEngagement]);

  useEffect(() => {
    return () => {
      chatAbortRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    if (!engagementId) return;
    let cancelled = false;
    setThreadsLoading(true); setThreadsError('');
    api.get(threadRoot).then(({ data }) => {
      if (cancelled) return;
      setThreads(data);
      if (!searchParams.get('chat') && data.length) selectThread(data[0].id, true);
    }).catch(() => { if (!cancelled) setThreadsError('Conversations could not be loaded. Retry before sending.'); })
      .finally(() => { if (!cancelled) setThreadsLoading(false); });
    return () => { cancelled = true; };
  }, [engagementId, historyReload]);

  useEffect(() => {
    chatAbortRef.current?.abort();
    setLoading(false); setRenaming(false); setNoteSelectionUi(null);
    setInput(drafts.current[activeKey] || '');
    stickToBottomRef.current = true;
    setMessages([]); setHistoryError('');
    if (!engagementId || !threadId) { setHistoryLoading(false); return; }
    let cancelled = false;
    setHistoryLoading(true);
    api.get(`${threadRoot}/${threadId}/messages`)
      .then(({ data }) => { if (!cancelled) setMessages(data); })
      .catch(() => { if (!cancelled) setHistoryError('Chat history could not be loaded. Retry before sending.'); })
      .finally(() => { if (!cancelled) setHistoryLoading(false); });
    return () => { cancelled = true; };
  }, [engagementId, threadId, historyReload]);

  const loadModels = useCallback(async () => {
    setModelsLoading(true);
    try {
      const { data } = await api.get('/assistant/models');
      const list = data?.data ?? [];
      setModels(list);

    } catch {
      setModels([]);
      toast.error('AI is disabled or unavailable. Ask your administrator to review AI sharing settings.');
    } finally {
      setModelsLoading(false);
    }
  }, []);

  useEffect(() => {
    loadModels();
  }, [loadModels]);

  useLayoutEffect(() => {
    if (!stickToBottomRef.current) return;
    scrollChatToBottom();
  }, [messages, loading]);

  useEffect(() => {
    if (!engagementId) return;

    const handleMouseUp = (e) => {
      if (
        e.target?.closest?.('textarea') ||
        e.target?.closest?.('select') ||
        e.target?.closest?.('input') ||
        e.target?.closest?.('[data-assistant-note-popover]')
      ) {
        return;
      }
      const root = scrollContainerRef.current;
      if (!root) return;

      requestAnimationFrame(() => {
        const sel = document.getSelection();
        if (!sel || sel.rangeCount === 0) {
          setNoteSelectionUi(null);
          return;
        }
        if (!selectionFullyInside(root, sel)) {
          setNoteSelectionUi(null);
          return;
        }
        const text = markdownFromSelection(sel);
        if (!text.trim()) {
          setNoteSelectionUi(null);
          return;
        }
        let range;
        try {
          range = sel.getRangeAt(0);
        } catch {
          setNoteSelectionUi(null);
          return;
        }
        const rect = range.getBoundingClientRect();
        const centerX = rect.left + rect.width / 2;
        const left = Math.min(window.innerWidth - 100, Math.max(100, centerX));
        const top = Math.min(window.innerHeight - 52, rect.bottom + 8);
        setNoteSelectionUi({ text: text.replace(/\r\n/g, '\n'), left, top });
      });
    };

    document.addEventListener('mouseup', handleMouseUp);
    return () => document.removeEventListener('mouseup', handleMouseUp);
  }, [engagementId]);

  useEffect(() => {
    const onSel = () => {
      const sel = document.getSelection();
      if (!sel || sel.isCollapsed || sel.rangeCount === 0) {
        setNoteSelectionUi(null);
        return;
      }
      const root = scrollContainerRef.current;
      if (!root || !selectionFullyInside(root, sel)) {
        setNoteSelectionUi(null);
      }
    };
    document.addEventListener('selectionchange', onSel);
    return () => document.removeEventListener('selectionchange', onSel);
  }, []);



  const newChat = async () => {
    if (loading || threadBusy || !engagementId) return;
    setThreadBusy(true);
    try {
      const { data } = await api.post(threadRoot, { title: 'New chat' });
      setThreads(previous => [data, ...previous]); selectThread(data.id);
    } catch (e) { toast.error(e.message || 'Conversation could not be created.'); }
    finally { setThreadBusy(false); }
  };
  const renameChat = async () => {
    if (!threadId || !titleInput.trim() || threadBusy) return;
    setThreadBusy(true);
    try {
      const { data } = await api.patch(`${threadRoot}/${threadId}`, { title: titleInput.trim() });
      setThreads(previous => previous.map(thread => thread.id === data.id ? data : thread)); setRenaming(false);
    } catch (e) { toast.error(e.message || 'Conversation could not be renamed.'); }
    finally { setThreadBusy(false); }
  };
  const deleteChat = async () => {
    const target = deleteTarget; setDeleteTarget(null);
    if (!target || loading || threadBusy) return;
    setThreadBusy(true);
    try {
      await api.delete(`${threadRoot}/${target.id}`);
      const remaining = threads.filter(thread => thread.id !== target.id);
      setThreads(remaining); delete drafts.current[`${engagementId}:${target.id}`];
      if (threadId === target.id) selectThread(remaining[0]?.id || '', true);
      toast.success('Conversation deleted');
    } catch { toast.error('Conversation could not be deleted. Your history is still available.'); }
    finally { setThreadBusy(false); }
  };

  const stopGeneration = useCallback(() => {
    chatAbortRef.current?.abort();
  }, []);

  const send = async () => {
    const text = input.trim();
    if (!text || !model || historyLoading || historyError || threadsError || loading || !engagementId || !threadId) return;
    const requestKey = activeKey;
    const savePath = `${threadRoot}/${threadId}/messages`;
    const updateMessages = change => { if (activeKeyRef.current === requestKey) setMessages(change); };

    stickToBottomRef.current = true;

    const userMsg = { role: 'user', content: text };
    const nextMessages = [...messages, userMsg];
    updateMessages(nextMessages);
    setInput('');
    drafts.current[requestKey] = '';
    setLoading(true);

    let assistantContent = '';
    let shouldSave = true;

    updateMessages((prev) => [...prev, { role: 'assistant', content: '' }]);

    const systemText = settings.assistant_system_prompt?.trim() || '';
    const contextLimit = getEffectiveAssistantContextLimit(selectedModelMeta, settings.assistant_context_limit);
    const { pruned, trimmed } = pruneMessagesToFit(nextMessages, systemText, contextLimit);
    if (trimmed) toast('Context trimmed — oldest messages removed to fit token budget', { icon: '✂️' });
    const apiMessages = [];
    if (systemText) {
      apiMessages.push({ role: 'system', content: systemText });
    }
    apiMessages.push(...pruned.map(({ role, content }) => ({ role, content })));

    const ac = new AbortController();
    chatAbortRef.current = ac;

    const decoder = new TextDecoder();
    let carry = '';

    try {
      const res = await fetch(`/api/assistant/engagements/${engagementId}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': api.defaults.headers.common['X-CSRF-Token'] || '' },
        body: JSON.stringify({
          model,
          thread_id: threadId,
          messages: apiMessages,
          stream: true,
        }),
        signal: ac.signal,
      });

      if (!res.ok) {
        const errText = await res.text().catch(() => res.statusText);
        throw new Error(errText || `HTTP ${res.status}`);
      }

      const reader = res.body?.getReader();
      if (!reader) throw new Error('No response body');

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        carry += decoder.decode(value, { stream: true });
        const { rest, deltas, hadError, lookups, notices } = parseSseLines(carry);
        carry = rest;
        for (const notice of notices) toast(notice);
        if (lookups.length) updateMessages(previous => {
          const copy = [...previous]; const last = copy.length - 1;
          if (copy[last]?.role === 'assistant') copy[last] = { ...copy[last], lookup: lookups.at(-1) };
          return copy;
        });
        if (deltas.length) {
          assistantContent += deltas.join('');
          updateMessages((prev) => {
            const copy = [...prev];
            const last = copy.length - 1;
            if (last >= 0 && copy[last].role === 'assistant') {
              copy[last] = { ...copy[last], content: assistantContent };
            }
            return copy;
          });
        }
        if (hadError) throw new Error(hadError);
      }

      const { deltas: tailDeltas, hadError: tailErr } = parseSseLines(carry + '\n');
      if (tailDeltas.length) {
        assistantContent += tailDeltas.join('');
        updateMessages((prev) => {
          const copy = [...prev];
          const last = copy.length - 1;
          if (last >= 0 && copy[last].role === 'assistant') {
            copy[last] = { ...copy[last], content: assistantContent };
          }
          return copy;
        });
      }
      if (tailErr) throw new Error(tailErr);
    } catch (e) {
      const aborted =
        (typeof DOMException !== 'undefined' && e instanceof DOMException && e.name === 'AbortError') ||
        (e instanceof Error && e.name === 'AbortError');
      if (aborted) {
        const { deltas: tailDeltas } = parseSseLines(carry + '\n');
        if (tailDeltas.length) assistantContent += tailDeltas.join('');
        updateMessages((prev) => {
          if (!prev.length || prev[prev.length - 1]?.role !== 'assistant') return prev;
          const copy = [...prev];
          const last = copy.length - 1;
          copy[last] = { ...copy[last], content: assistantContent };
          return copy;
        });
      } else {
        const raw = e instanceof Error ? e.message : String(e);
        const msg = raw || 'Request failed';
        toast.error(msg.length > 120 ? `${msg.slice(0, 120)}…` : msg);
        shouldSave = Boolean(assistantContent.trim());
        if (shouldSave) {
          assistantContent += '\n\n> Reply interrupted. Send a follow-up to continue from the available context.';
          updateMessages(previous => {
            const copy = [...previous]; const last = copy.length - 1;
            if (copy[last]?.role === 'assistant') copy[last] = { ...copy[last], content: assistantContent };
            return copy;
          });
        } else {
          if (activeKeyRef.current === requestKey) { setInput(text); drafts.current[requestKey] = text; }
          updateMessages((prev) => {
            const p = [...prev];
            if (p.length && p[p.length - 1]?.role === 'assistant') p.pop();
            if (p.length && p[p.length - 1]?.role === 'user') p.pop();
            return p;
          });
        }
      }
    } finally {
      if (chatAbortRef.current === ac) chatAbortRef.current = null;
      if (activeKeyRef.current === requestKey) setLoading(false);
    }

    if (shouldSave && assistantContent) {
      try {
        await api.post(savePath, [
          { role: 'user', content: text },
          { role: 'assistant', content: assistantContent },
        ]);
        if (activeKeyRef.current === requestKey) {
          const { data } = await api.get(threadRoot);
          if (activeKeyRef.current === requestKey) setThreads(data);
        }
      } catch { toast.error('This reply could not be saved. Copy it before leaving or reloading.'); }
    }
  };

  const onKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      send();
    }
  };

  const contextUsedEstimate = useMemo(
    () => estimateChatTokens(messages, settings.assistant_system_prompt || ''),
    [messages, settings.assistant_system_prompt],
  );
  const selectedModelMeta = useMemo(() => models.find((m) => m.id === model), [models, model]);

  if (!engagementId) {
    return (
      <div className="flex h-full min-h-0 flex-col overflow-hidden">
        <div className="page-header shrink-0 !mb-3">
          <h1 className="page-title flex items-center gap-2">
            <MessageSquare className="h-6 w-6 text-accent" />
            Assistant
          </h1>
        </div>
        <div className="card flex min-h-0 flex-1 items-center justify-center py-10 text-center text-sm text-text-muted">
          Open the Assistant from an engagement in the sidebar (each engagement has its own chat history).
        </div>
      </div>
    );
  }

  const engagementLabel =
    String(current?.id) === String(engagementId) && current?.name ? current.name : null;

  const llmConnected = !modelsLoading && models.length > 0;

  const contextLimitTokens = getEffectiveAssistantContextLimit(selectedModelMeta, settings.assistant_context_limit);
  const contextLimitHint = (() => {
    const override = parseInt(settings.assistant_context_limit || '', 10);
    if (Number.isFinite(override) && override >= 1024) return 'Manual budget (Settings)';
    if (
      typeof selectedModelMeta?.context_length === 'number' &&
      Number.isFinite(selectedModelMeta.context_length) &&
      selectedModelMeta.context_length >= 1024
    ) {
      return 'Reported by local LM';
    }
    return 'Default budget';
  })();

  return (
    <div className="flex h-full min-h-0 flex-col overflow-hidden">
      <div className="page-header shrink-0 !mb-3">
        <div>
          <h1 className="page-title flex items-center gap-2">
            <MessageSquare className="h-6 w-6 text-accent" />
            Assistant
          </h1>
          <p className="sr-only">Separate conversations for {engagementLabel || 'this engagement'}. Each chat keeps its own history.</p>
          {!llmConnected && <p className="text-xs text-text-muted">AI is disabled or unavailable. Check the connection in Settings.</p>}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <NavLink
            to="/settings"
            className="btn-secondary flex items-center gap-2 text-sm"
            title="Appearance & system instructions"
          >
            <Settings className="h-4 w-4" />
            Settings
          </NavLink>
          <button type="button" onClick={loadModels} aria-label="Refresh models" className="btn-secondary flex items-center gap-2 text-sm" disabled={modelsLoading}>
            <RefreshCw className={`h-4 w-4 ${modelsLoading ? 'animate-spin' : ''}`} />
            <span className="hidden sm:inline">Refresh models</span>
          </button>

        </div>
      </div>

      <p className="mb-3 text-xs text-text-muted" title="Looks up this engagement’s records and associated source; credential secrets and other chats are excluded.">Engagement context connected · {model || 'Choose a model'} · <NavLink to="/settings">Settings</NavLink></p>

      <div className="flex min-h-0 flex-1 flex-col gap-3 lg:flex-row">
        <aside aria-label="Conversations" className="flex min-h-0 shrink-0 items-center gap-2 rounded-xl border border-border bg-card p-2 lg:w-60 lg:flex-col lg:items-stretch lg:p-3">
          <button type="button" className="btn-primary flex shrink-0 items-center justify-center gap-2 lg:w-full" onClick={newChat} disabled={loading || threadBusy || threadsLoading}>
            <Plus className="h-4 w-4" /> New chat
          </button>
          {threadsLoading && <p role="status" className="mt-3 text-xs text-text-muted">Loading conversations…</p>}
          {threadsError && <div role="alert" className="mt-3 text-sm">{threadsError}<button className="btn-secondary mt-2" onClick={() => setHistoryReload(value => value + 1)}>Retry conversations</button></div>}
          <div className="flex min-h-0 min-w-0 flex-1 gap-1 overflow-x-auto overscroll-contain lg:mt-1 lg:flex-col lg:overflow-x-hidden lg:overflow-y-auto">
            {threads.map(thread => <button key={thread.id} type="button" aria-current={thread.id === threadId ? 'page' : undefined} disabled={loading || threadBusy}
              onClick={() => selectThread(thread.id)} className={clsx('max-w-52 shrink-0 truncate rounded-lg px-3 py-2 text-left text-sm lg:max-w-none', thread.id === threadId ? 'bg-accent/10 text-accent font-medium' : 'hover:bg-input text-text-secondary')}>
              {thread.title}
            </button>)}
          </div>
          {!threadsLoading && !threadsError && !threads.length && <p className="mt-3 text-xs text-text-muted">Start a chat for your first topic.</p>}
          {loading && <p className="mt-3 text-xs text-text-muted">Stop the reply to switch conversations.</p>}
        </aside>
        <section aria-label="Current conversation" className="flex min-h-0 min-w-0 flex-1 flex-col">
          {activeThread && <div className="mb-2 flex shrink-0 flex-wrap items-center gap-2">
            {renaming ? <form className="flex min-w-0 flex-1 gap-2" onSubmit={e => { e.preventDefault(); renameChat(); }}>
              <input autoFocus aria-label="Conversation title" className="input min-w-0 flex-1" value={titleInput} maxLength={160} onChange={e => setTitleInput(e.target.value)} />
              <button className="btn-primary" disabled={threadBusy || !titleInput.trim()}>Save</button><button type="button" className="btn-ghost" onClick={() => setRenaming(false)}>Cancel</button>
            </form> : <h2 className="min-w-0 flex-1 truncate font-medium" title={activeThread.title}>{activeThread.title}</h2>}
            {!renaming && <button type="button" aria-label="Rename conversation" className="btn-ghost" disabled={loading || threadBusy} onClick={() => { setTitleInput(activeThread.title); setRenaming(true); }}><Pencil className="h-4 w-4" /></button>}
            <button type="button" aria-label="Delete conversation" className="btn-ghost" disabled={loading || threadBusy} onClick={() => setDeleteTarget(activeThread)}><Trash2 className="h-4 w-4" /></button>
          </div>}
      {historyLoading && <p role="status" className="text-sm text-text-muted">Loading chat history…</p>}
      {historyError && <div role="alert" className="card text-sm mb-3">{historyError}<button className="btn-secondary ml-3" onClick={() => setHistoryReload(value => value + 1)}>Retry history</button></div>}
      <div className="card flex min-h-0 flex-1 flex-col !p-3 overflow-hidden">
        <div
          ref={scrollContainerRef}
          onScroll={syncStickToBottomFromScroll}
          className="min-h-0 flex-1 space-y-3 overflow-y-auto overscroll-contain p-1"
        >
          {messages.length === 0 && (
            <p className="py-8 text-center text-sm text-text-muted">
              {threadId ? 'Ask a question to start this conversation.' : 'Choose New chat to start a conversation.'}
            </p>
          )}
          {messages.map((m, i) => {
            const streamingHere = loading && i === messages.length - 1 && m.role === 'assistant';
            return (
              <div
                key={i}
                className={`rounded-xl border px-3 py-2.5 text-sm transition-shadow duration-300 ${
                  m.role === 'user'
                    ? 'ml-8 border-accent/30 bg-accent/5 text-text-primary'
                    : clsx(
                        'mr-8 border-border bg-input/50 text-text-secondary',
                        streamingHere &&
                          !m.content &&
                          'shadow-[0_0_0_1px_rgb(var(--color-accent)/0.35)] ring-1 ring-accent/20',
                      )
                }`}
              >
                <div className="mb-1 text-2xs font-medium uppercase tracking-wide text-text-muted">{m.role}</div>
                {streamingHere && m.lookup && <p role="status" className="mb-2 text-xs text-text-muted">{m.lookup.tool.includes('source') ? 'Checking associated source…' : 'Looking up engagement records…'}</p>}
                <div className="text-sm leading-relaxed [&_.markdown-body]:text-sm [&_.markdown-body]:leading-relaxed [&_.markdown-body_h1]:!text-base [&_.markdown-body_h2]:!text-sm [&_.markdown-body_h3]:!text-sm [&_.markdown-body_pre]:!text-xs">
                  {m.content ? (
                    <MarkdownViewer content={m.content} allowImages={false} />
                  ) : streamingHere ? (
                    <ThinkingIndicator />
                  ) : null}
                </div>
              </div>
            );
          })}
        </div>

        <div className="mt-2 shrink-0 border-t border-border pt-2">
          <label className="label">Message</label>
          <textarea
            className="textarea !min-h-0 h-16 !resize-none overflow-y-auto"
            placeholder="Type a message… (Enter to send, Shift+Enter for newline)"
            value={input}
            onChange={(e) => { setInput(e.target.value); drafts.current[activeKey] = e.target.value; }}
            onKeyDown={onKeyDown}
            disabled={!threadId || historyLoading || !!historyError || !!threadsError || loading || !model}
          />
          <div className="mt-2 flex flex-wrap items-center gap-3">
            <ContextUsageDonut
              used={contextUsedEstimate}
              limit={contextLimitTokens}
              limitHint={contextLimitHint}
              variant="toolbar"
            />
            <div className="ml-auto flex shrink-0 flex-wrap items-center justify-end gap-2">
              {loading && (
                <button type="button" onClick={stopGeneration} className="btn-secondary flex items-center gap-2">
                  <Square className="h-3.5 w-3.5 fill-current" />
                  Stop
                </button>
              )}
              <button type="button" onClick={send} className="btn-primary flex items-center gap-2" disabled={!threadId || historyLoading || !!historyError || !!threadsError || loading || !model || !input.trim()}>
                <Send className="h-4 w-4" />
                {loading ? 'Thinking…' : 'Send'}
              </button>
            </div>
          </div>
        </div>
      </div>

        </section>
      </div>
      <ConfirmDialog open={!!deleteTarget} title="Delete conversation?" message="Delete this conversation and its messages? Other conversations are retained." onCancel={() => setDeleteTarget(null)} onConfirm={deleteChat} />

      {noteSelectionUi && (
        <div
          data-assistant-note-popover
          className="fixed z-[70] -translate-x-1/2 rounded-xl border border-border bg-card px-2 py-1.5 shadow-card"
          style={{ left: noteSelectionUi.left, top: noteSelectionUi.top }}
        >
          <button
            type="button"
            className="btn-secondary flex items-center gap-2 whitespace-nowrap px-3 py-1.5 text-xs font-medium"
            onMouseDown={(e) => {
              e.preventDefault();
              e.stopPropagation();
              setNoteModal({ open: true, body: noteSelectionUi.text });
              setNoteSelectionUi(null);
            }}
          >
            <StickyNote className="h-3.5 w-3.5 shrink-0" />
            Add to asset note
          </button>
        </div>
      )}

      <AssistantAddNoteToAssetModal
        open={noteModal.open}
        engagementId={engagementId}
        initialBody={noteModal.body}
        onClose={() => setNoteModal({ open: false, body: '' })}
      />
    </div>
  );
}
