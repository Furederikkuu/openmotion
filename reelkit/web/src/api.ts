import type { Project } from './model';

export type ProjectSummary = { id: string; name: string; state: string; error?: string; job?: string; updated: number };
export type Job = { id: string; state: 'running' | 'done' | 'error'; progress: number; message: string; error: string | null };

const OFFLINE = "Can't reach ReelKit. Make sure the black ReelKit window is still open (or start it again with Start ReelKit.bat), then refresh this page.";

// fetch() only throws when the server can't be reached at all.
const call = (input: string, init?: RequestInit) =>
  fetch(input, init).catch(() => {
    throw new Error(OFFLINE);
  });

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let msg = res.statusText;
    try {
      msg = (await res.json()).detail ?? msg;
    } catch {
      /* not JSON */
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => call('/api/health').then((r) => json<{ projectsDir: string; model: string; language: string; claude?: boolean }>(r)),
  list: () => call('/api/projects').then((r) => json<ProjectSummary[]>(r)),
  get: (id: string) => call(`/api/projects/${id}`).then((r) => json<Project>(r)),
  save: (id: string, p: Project) =>
    call(`/api/projects/${id}`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(p) }).then((r) =>
      json<{ ok: true }>(r),
    ),
  job: (id: string) => call(`/api/jobs/${id}`).then((r) => json<Job>(r)),
  create: (file: File, opts: { name: string; lang: string; size: string; maxGap: number; proofread?: boolean }) => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('name', opts.name);
    fd.append('lang', opts.lang);
    fd.append('size', opts.size);
    fd.append('max_gap', String(opts.maxGap));
    fd.append('proofread', opts.proofread ? 'true' : 'false');
    return call('/api/projects', { method: 'POST', body: fd }).then((r) => json<{ id: string; job: string }>(r));
  },
  exportStart: (id: string) => call(`/api/projects/${id}/export`, { method: 'POST' }).then((r) => json<{ job: string }>(r)),
  cutoutStart: (id: string) => call(`/api/projects/${id}/cutout`, { method: 'POST' }).then((r) => json<{ job: string }>(r)),
  autoEdit: (id: string, o: { mode: string; instructions: string; reference: File | null }) => {
    const fd = new FormData();
    fd.append('mode', o.mode);
    fd.append('instructions', o.instructions);
    if (o.reference) fd.append('reference', o.reference);
    return call(`/api/projects/${id}/auto-edit`, { method: 'POST', body: fd }).then((r) => json<{ job: string }>(r));
  },
  mediaUrl: (id: string, file: string) => `/api/projects/${id}/media/${encodeURIComponent(file)}`,
};
