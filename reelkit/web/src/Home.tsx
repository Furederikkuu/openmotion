import { useEffect, useRef, useState } from 'react';
import { api, type Job, type ProjectSummary } from './api';

export function Home({ onOpen }: { onOpen: (id: string) => void }) {
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [folder, setFolder] = useState('');
  const [busy, setBusy] = useState<{ id: string; jobId: string; job: Job | null } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [lang, setLang] = useState('taglish');
  const [hasClaude, setHasClaude] = useState(false);
  const [proof, setProof] = useState(true);
  const [size, setSize] = useState('turbo');
  const [tight, setTight] = useState(0.35);
  const input = useRef<HTMLInputElement>(null);

  const refresh = () => api.list().then(setProjects, (e) => setErr(String(e.message ?? e)));
  useEffect(() => {
    refresh();
    api.health().then((h) => {
      setFolder(h.projectsDir);
      setSize(h.model);
      setLang(h.language === 'tl' ? 'taglish' : h.language);
      setHasClaude(!!h.claude);
    }).catch(() => setErr('The ReelKit server is not running. Start it with the ReelKit start script.'));
  }, []);

  useEffect(() => {
    if (!busy) return;
    const iv = setInterval(async () => {
      try {
        const job = await api.job(busy.jobId);
        setBusy((b) => (b ? { ...b, job } : b));
        if (job.state === 'done') {
          clearInterval(iv);
          if (job.message?.startsWith('Proofreading skipped')) {
            setErr(`${job.message}. The captions are Whisper's own; you can open the project below.`);
            setBusy(null);
            refresh();
          } else onOpen(busy.id);
        } else if (job.state === 'error') {
          clearInterval(iv);
          setErr(job.error ?? 'Import failed');
          setBusy(null);
          refresh();
        }
      } catch (e) {
        clearInterval(iv);
        setErr(String((e as Error).message));
        setBusy(null);
      }
    }, 800);
    return () => clearInterval(iv);
  }, [busy?.id]);

  const start = async (file: File) => {
    setErr(null);
    try {
      const res = await api.create(file, { name: file.name.replace(/\.[^.]+$/, ''), lang, size, maxGap: tight, proofread: hasClaude && proof });
      setBusy({ id: res.id, jobId: res.job, job: { id: res.job, state: 'running', progress: 0, message: 'Uploading', error: null } });
    } catch (e) {
      setErr(String((e as Error).message));
    }
  };

  return (
    <div className="home">
      <h1>ReelKit</h1>
      <p className="muted">Drop in a raw talking-head clip. ReelKit transcribes it, cuts the dead air and adds captions, then opens it on the timeline.</p>

      {busy ? (
        <div className="card progress">
          <div className="bar"><div style={{ width: `${Math.round((busy.job?.progress ?? 0) * 100)}%` }} /></div>
          <p>{busy.job?.message ?? 'Working'}…</p>
          <p className="muted small">Transcribing runs on this computer. A 1-minute clip takes about a minute with the turbo model.</p>
        </div>
      ) : (
        <div
          className="card drop"
          onClick={() => input.current?.click()}
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            const f = e.dataTransfer.files[0];
            if (f) start(f);
          }}
        >
          <strong>Drop a video here</strong> or click to choose one
          <input ref={input} type="file" accept="video/*" hidden onChange={(e) => e.target.files?.[0] && start(e.target.files[0])} />
          <div className="opts" onClick={(e) => e.stopPropagation()}>
            <label>Speech
              <select value={lang} onChange={(e) => setLang(e.target.value)}>
                <option value="taglish">Taglish</option>
                <option value="tl">Tagalog only</option>
                <option value="en">English</option>
              </select>
            </label>
            <label>Accuracy
              <select value={size} onChange={(e) => setSize(e.target.value)}>
                <option value="large-v3">Most accurate (large, slow)</option>
                <option value="turbo">Best (turbo)</option>
                <option value="medium">Good (medium)</option>
                <option value="small">Fast (small)</option>
              </select>
            </label>
            {hasClaude && (
              <label className="check">
                <input type="checkbox" checked={proof} onChange={(e) => setProof(e.target.checked)} />
                Proofread with Claude
              </label>
            )}
            <label>Pauses kept up to
              <select value={tight} onChange={(e) => setTight(Number(e.target.value))}>
                <option value={0.2}>0.2 s (tight)</option>
                <option value={0.35}>0.35 s (natural)</option>
                <option value={0.6}>0.6 s (relaxed)</option>
              </select>
            </label>
          </div>
        </div>
      )}
      {err && <p className="error">{err}</p>}

      <h2>Projects</h2>
      {projects.length === 0 && <p className="muted">No projects yet.</p>}
      <ul className="projects">
        {projects.map((p) => (
          <li key={p.id}>
            <button disabled={p.state !== 'ready'} onClick={() => onOpen(p.id)}>
              <strong>{p.name}</strong>
              <span className="muted small">
                {p.state === 'ready' ? new Date(p.updated * 1000).toLocaleString() : p.state === 'error' ? `Failed: ${p.error}` : 'Processing…'}
              </span>
            </button>
          </li>
        ))}
      </ul>
      {folder && <p className="muted small">Projects are saved in {folder}</p>}
    </div>
  );
}
