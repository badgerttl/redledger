/**
 * Parse one buffer-chunk of SSE data from /api/assistant/chat.
 * Returns content tokens, lookup progress, context notices, errors and the unconsumed remainder.
 */
export function parseSseLines(buffer) {
  const lines = buffer.split('\n');
  const rest = lines.pop() ?? '';
  const deltas = [];
  const lookups = [];
  const notices = [];
  let hadError = null;
  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed.startsWith('data:')) continue;
    const data = trimmed.slice(5).trim();
    if (data === '[DONE]') continue;
    try {
      const j = JSON.parse(data);
      if (j.error?.message) {
        hadError = j.error.message;
        continue;
      }
      if (typeof j.context_notice === 'string') notices.push(j.context_notice);
      if (j.context_lookup && typeof j.context_lookup.tool === 'string') lookups.push(j.context_lookup);
      const c = j.choices?.[0]?.delta?.content;
      if (typeof c === 'string' && c.length) deltas.push(c);
    } catch {
      /* ignore partial JSON */
    }
  }
  return { rest, deltas, hadError, lookups, notices };
}
