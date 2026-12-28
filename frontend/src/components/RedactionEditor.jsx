import { useId, useRef, useState } from 'react';

const clamp = (value, min, max) => Math.max(min, Math.min(max, value));

export default function RedactionEditor({ src, alt, rectangles, onChange, disabled }) {
  const [size, setSize] = useState(null);
  const [selected, setSelected] = useState(null);
  const [failed, setFailed] = useState(false);
  const [history, setHistory] = useState([]);
  const surface = useRef(null);
  const gesture = useRef(null);
  const instructions = useId();
  const commit = next => { setHistory(previous => [...previous.slice(-49), rectangles]); onChange(next); };
  const point = event => {
    const bounds = surface.current.getBoundingClientRect();
    return [clamp((event.clientX - bounds.left) * size[0] / bounds.width, 0, size[0]), clamp((event.clientY - bounds.top) * size[1] / bounds.height, 0, size[1])];
  };
  const start = (event, index = null, corner = null) => {
    if (disabled || !size || event.button !== 0 || gesture.current) return;
    if (index === null && rectangles.length >= 100) return;
    event.preventDefault(); event.stopPropagation();
    surface.current.focus(); surface.current.setPointerCapture(event.pointerId);
    gesture.current = { start: point(event), before: rectangles, index, corner, pointer: event.pointerId };
    setSelected(index ?? rectangles.length);
  };
  const move = event => {
    const g = gesture.current;
    if (!g || g.pointer !== event.pointerId) return;
    const [px, py] = point(event);
    let rectangle;
    if (g.index === null) {
      const x = Math.floor(Math.min(px, g.start[0])), y = Math.floor(Math.min(py, g.start[1]));
      rectangle = [x, y, Math.ceil(Math.max(px, g.start[0])) - x, Math.ceil(Math.max(py, g.start[1])) - y];
      onChange([...g.before, rectangle]);
    } else {
      const [x, y, w, h] = g.before[g.index];
      if (g.corner) {
        const left = g.corner.includes('w') ? clamp(Math.floor(px), 0, x + w - 1) : x;
        const top = g.corner.includes('n') ? clamp(Math.floor(py), 0, y + h - 1) : y;
        const right = g.corner.includes('e') ? clamp(Math.ceil(px), x + 1, size[0]) : x + w;
        const bottom = g.corner.includes('s') ? clamp(Math.ceil(py), y + 1, size[1]) : y + h;
        rectangle = [left, top, right - left, bottom - top];
      } else rectangle = [clamp(x + Math.round(px - g.start[0]), 0, size[0] - w), clamp(y + Math.round(py - g.start[1]), 0, size[1] - h), w, h];
      onChange(g.before.map((r, i) => i === g.index ? rectangle : r));
    }
  };
  const finish = (event, cancel = false) => {
    const g = gesture.current;
    if (!g || g.pointer !== event.pointerId) return;
    gesture.current = null;
    if (cancel) onChange(g.before);
    else {
      const valid = rectangles.filter(r => r[2] > 0 && r[3] > 0);
      onChange(valid);
      if (JSON.stringify(valid) !== JSON.stringify(g.before)) setHistory(previous => [...previous.slice(-49), g.before]);
    }
    if (surface.current.hasPointerCapture(event.pointerId)) surface.current.releasePointerCapture(event.pointerId);
  };
  const remove = () => { commit(rectangles.filter((_, i) => i !== selected)); setSelected(null); };
  const keyboard = event => {
    if (disabled) return;
    if (event.key === 'Escape' && gesture.current) { event.preventDefault(); finish({ pointerId: gesture.current.pointer }, true); return; }
    if (selected === null || !rectangles[selected]) return;
    if (event.key === 'Delete' || event.key === 'Backspace') { event.preventDefault(); remove(); return; }
    const direction = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key];
    if (!direction) return;
    event.preventDefault();
    const [x, y, w, h] = rectangles[selected];
    const step = event.shiftKey ? 10 : 1;
    const [dx, dy] = direction.map(n => n * step);
    const next = event.altKey ? [x, y, clamp(w + dx, 1, size[0] - x), clamp(h + dy, 1, size[1] - y)] : [clamp(x + dx, 0, size[0] - w), clamp(y + dy, 0, size[1] - h), w, h];
    commit(rectangles.map((r, i) => i === selected ? next : r));
  };
  return <div className="surface-muted p-4 rounded-lg space-y-3">
    <p className="eyebrow">Redaction preview</p>
    <p id={instructions} className="text-sm text-text-muted">Drag across the image to cover sensitive content. Drag a box to move it, or its corners to resize. You can add multiple areas.</p>
    <div className="flex flex-wrap gap-2">
      <button type="button" className="btn-secondary text-xs" disabled={disabled || !size || rectangles.length >= 100} onClick={() => { const w = Math.max(1, Math.round(size[0] / 4)), h = Math.max(1, Math.round(size[1] / 4)); commit([...rectangles, [Math.floor((size[0] - w) / 2), Math.floor((size[1] - h) / 2), w, h]]); setSelected(rectangles.length); surface.current.focus(); }}>Add area</button>
      <button type="button" className="btn-secondary text-xs" disabled={disabled || !history.length} onClick={() => { onChange(history[history.length - 1]); setHistory(history.slice(0, -1)); setSelected(null); }}>Undo</button>
      <button type="button" className="btn-ghost text-xs" disabled={disabled || !rectangles[selected]} onClick={remove}>Remove selected</button>
      <button type="button" className="btn-ghost text-xs" disabled={disabled || !rectangles.length} onClick={() => { commit([]); setSelected(null); }}>Clear areas</button>
    </div>
    {failed && <p role="alert">Image could not be loaded. Reload the page to try again.</p>}
    <div ref={surface} role="group" aria-label="Redaction canvas" aria-describedby={instructions} tabIndex={0}
      className="relative w-fit max-w-full mx-auto select-none outline-offset-4 focus-visible:outline focus-visible:outline-2 focus-visible:outline-accent"
      style={{ touchAction: 'none', cursor: disabled ? 'default' : 'crosshair' }}
      onPointerDown={start} onPointerMove={move} onPointerUp={event => finish(event)} onPointerCancel={event => finish(event, true)} onLostPointerCapture={event => finish(event, true)} onKeyDown={keyboard}>
      <img src={src} alt={alt} draggable={false} className="block max-w-full max-h-[560px] rounded-sm" onError={() => { setFailed(true); setSize(null); }} onLoad={event => { setFailed(false); setSize([event.target.naturalWidth, event.target.naturalHeight]); }} />
      {size && rectangles.map(([x, y, w, h], index) => <div key={index} data-redaction-area={index} onPointerDown={event => start(event, index)}
        className={`absolute bg-black ${selected === index ? 'outline outline-2 outline-accent' : 'outline outline-1 outline-white/60'}`}
        style={{ left: `${x / size[0] * 100}%`, top: `${y / size[1] * 100}%`, width: `${w / size[0] * 100}%`, height: `${h / size[1] * 100}%`, cursor: 'move' }}>
        {selected === index && ['nw', 'ne', 'sw', 'se'].map(corner => <span key={corner} data-corner={corner} onPointerDown={event => start(event, index, corner)} className="absolute w-6 h-6 flex items-center justify-center" style={{ left: corner.includes('w') ? 0 : '100%', top: corner.includes('n') ? 0 : '100%', transform: 'translate(-50%, -50%)', cursor: `${corner}-resize` }}><span className="w-2.5 h-2.5 bg-white border border-gray-700 rounded-sm" /></span>)}
      </div>)}
    </div>
    <div className="flex flex-wrap gap-2" aria-label="Redaction areas">{rectangles.map((_, i) => <button type="button" key={i} className="btn-secondary text-xs" aria-pressed={selected === i} disabled={disabled} onClick={() => { setSelected(i); surface.current.focus(); }}>Area {i + 1}</button>)}</div>
    <p className="text-xs text-text-muted" role="status">{rectangles.length} area{rectangles.length === 1 ? '' : 's'} selected for redaction. Original evidence is preserved.</p>
    <p className="text-xs text-text-muted">Keyboard: add or select an area, then use arrow keys to move, Alt + arrows to resize, Shift for larger steps, and Delete to remove.</p>
  </div>;
}
