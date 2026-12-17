import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from './api';
import type { Project } from './model';

type SaveState = 'saved' | 'saving' | 'unsaved' | 'error';
const LIMIT = 200;

/** Project state with undo/redo and autosave. `commit` adds an undo step;
 *  `preview` changes state without one (used while dragging, then commit at drop). */
export function useProject(id: string) {
  const [project, setProject] = useState<Project | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saveState, setSaveState] = useState<SaveState>('saved');
  const past = useRef<Project[]>([]);
  const future = useRef<Project[]>([]);
  const base = useRef<Project | null>(null); // state before an in-progress drag
  const [, bump] = useState(0);

  useEffect(() => {
    api.get(id).then(setProject, (e) => setError(String(e.message ?? e)));
  }, [id]);

  // Autosave 700 ms after the last change.
  const first = useRef(true);
  useEffect(() => {
    if (!project) return;
    if (first.current) {
      first.current = false;
      return;
    }
    setSaveState('unsaved');
    const t = setTimeout(() => {
      setSaveState('saving');
      api.save(id, project).then(
        () => setSaveState('saved'),
        () => setSaveState('error'),
      );
    }, 700);
    return () => clearTimeout(t);
  }, [id, project]);

  const preview = useCallback((fn: (p: Project) => Project) => {
    setProject((p) => {
      if (!p) return p;
      if (!base.current) base.current = p;
      return fn(p);
    });
  }, []);

  const commit = useCallback((fn?: (p: Project) => Project) => {
    setProject((p) => {
      if (!p) return p;
      const before = base.current ?? p;
      base.current = null;
      const next = fn ? fn(p) : p;
      if (next === before) return next;
      past.current = [...past.current.slice(-LIMIT + 1), before];
      future.current = [];
      bump((n) => n + 1);
      return next;
    });
  }, []);

  const undo = useCallback(() => {
    setProject((p) => {
      const prev = past.current.pop();
      if (!p || !prev) return p;
      future.current.push(p);
      bump((n) => n + 1);
      return prev;
    });
  }, []);

  const redo = useCallback(() => {
    setProject((p) => {
      const next = future.current.pop();
      if (!p || !next) return p;
      past.current.push(p);
      bump((n) => n + 1);
      return next;
    });
  }, []);

  return {
    project,
    error,
    saveState,
    preview,
    commit,
    undo,
    redo,
    canUndo: past.current.length > 0,
    canRedo: future.current.length > 0,
  };
}
