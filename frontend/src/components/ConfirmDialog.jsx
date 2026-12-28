import { useEffect, useId, useRef } from 'react';

export default function ConfirmDialog({ open, title, message, onConfirm, onCancel }) {
  const titleId = useId();
  const panel = useRef(null);
  useEffect(() => {
    if (!open) return;
    const previous = document.activeElement;
    panel.current?.querySelector('button')?.focus();
    const key = event => {
      if (event.key === 'Escape') onCancel();
      if (event.key === 'Tab') {
        const buttons = [...panel.current.querySelectorAll('button')];
        const first = buttons[0], last = buttons.at(-1);
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
        if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
      }
    };
    document.addEventListener('keydown', key);
    return () => { document.removeEventListener('keydown', key); if (previous?.isConnected) previous.focus(); };
  }, [open]);
  if (!open) return null;
  return <div className="fixed inset-0 z-[80] flex items-center justify-center p-4">
    <div className="absolute inset-0 bg-black/60 backdrop-blur-sm" onClick={onCancel} aria-hidden="true" />
    <div ref={panel} role="alertdialog" aria-modal="true" aria-labelledby={titleId} className="relative bg-card border border-border rounded-xl p-5 w-full max-w-sm shadow-card-hover">
      <h3 id={titleId} className="text-lg font-semibold mb-2">{title}</h3>
      <p className="text-sm text-text-secondary mb-5">{message}</p>
      <div className="flex justify-end gap-3"><button onClick={onCancel} className="btn-secondary">Cancel</button><button onClick={onConfirm} className="btn-danger">Confirm</button></div>
    </div>
  </div>;
}
