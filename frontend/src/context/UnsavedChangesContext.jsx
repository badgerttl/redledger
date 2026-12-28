import { createContext, useCallback, useContext, useEffect, useId, useLayoutEffect, useRef } from 'react';
import { useBlocker } from 'react-router-dom';
import ConfirmDialog from '../components/ConfirmDialog';

const Context = createContext(null);
export function UnsavedChangesProvider({ children }) {
  const entries = useRef(new Map());
  const hasDirty = useCallback(() => [...entries.current.values()].some(Boolean), []);
  const setDirty = useCallback((id, dirty) => { if (dirty) entries.current.set(id, true); else entries.current.delete(id); }, []);
  const discardAll = useCallback(() => entries.current.clear(), []);
  const blocker = useBlocker(hasDirty);
  useEffect(() => {
    const beforeUnload = event => { if (hasDirty()) { event.preventDefault(); event.returnValue = ''; } };
    window.addEventListener('beforeunload', beforeUnload);
    return () => window.removeEventListener('beforeunload', beforeUnload);
  }, [hasDirty]);
  return <Context.Provider value={{ setDirty, hasDirty, discardAll }}>
    {children}
    <ConfirmDialog open={blocker.state === 'blocked'} title="Discard unsaved changes?" message="Your finding edits have not been saved. Stay here to keep editing, or confirm to leave."
      onCancel={() => blocker.reset?.()} onConfirm={() => { discardAll(); blocker.proceed?.(); }} />
  </Context.Provider>;
}
export function useUnsavedChanges(dirty) {
  const context = useContext(Context);
  const id = useId();
  useLayoutEffect(() => { context?.setDirty(id, dirty); return () => context?.setDirty(id, false); }, [context?.setDirty, id, dirty]);
  return useCallback(() => context?.setDirty(id, false), [context?.setDirty, id]);
}
export const useUnsavedRegistry = () => useContext(Context);
