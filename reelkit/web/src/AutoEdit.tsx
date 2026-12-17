import { useRef, useState } from 'react';
import { api, type Job } from './api';
import type { Project } from './model';

type Props = { id: string; onClose: () => void; onApplied: (p: Project) => void };

export function AutoEdit({ id, onClose, onApplied }: Props) {
  const [mode, setMode] = useState<'quick' | 'claude'>('quick');
  const [instructions, setInstructions] = useState('');
  const [job, setJob] = useState<Job | null>(null);
  const [log, setLog] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const ref = useRef<HTMLInputElement>(null);
  const running = job?.state === 'running';

  const run = async () => {
    setError(null);
    setLog([]);
    try {
      const { job: jid } = await api.autoEdit(id, { mode, instructions, reference: ref.current?.files?.[0] ?? null });
      setJob({ id: jid, state: 'running', progress: 0, message: 'Starting', error: null });
      const iv = setInterval(async () => {
        try {
          const j = await api.job(jid);
          setJob(j);
          setLog((l) => (l[l.length - 1] === j.message ? l : [...l, j.message].slice(-8)));
          if (j.state === 'running') return;
          clearInterval(iv);
          if (j.state === 'done') onApplied(await api.get(id));
          else setError(j.error ?? 'Auto edit failed');
        } catch (e) {
          clearInterval(iv);
          setError(String((e as Error).message));
        }
      }, 800);
    } catch (e) {
      setError(String((e as Error).message));
    }
  };

  return (
    <div className="modal-scrim" onClick={() => !running && onClose()}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <h2>Auto edit</h2>
        <div className="seg">
          <button className={mode === 'quick' ? 'on' : ''} onClick={() => setMode('quick')} disabled={running}>Quick</button>
          <button className={mode === 'claude' ? 'on' : ''} onClick={() => setMode('claude')} disabled={running}>With Claude</button>
        </div>
        <p className="muted small">
          {mode === 'quick'
            ? 'Splits long clips at sentence ends, alternates punch-ins and adds a hook title. Instant, no AI.'
            : 'Claude Code on this computer edits the timeline using your Claude subscription. It can follow your instructions and copy a reference reel. Takes a minute or two.'}
        </p>
        {mode === 'claude' && (
          <label>
            What should Claude do?
            <textarea rows={4} value={instructions} disabled={running} onChange={(e) => setInstructions(e.target.value)}
              placeholder="e.g. Keep it under 45 seconds, hook about the price, punch in on every key point" />
          </label>
        )}
        <label>
          Copy the style of a reference reel (optional)
          <input ref={ref} type="file" accept="video/*" disabled={running} />
        </label>
        {job && (
          <div className="joblog">
            {log.map((m, i) => <div key={i}>{m}</div>)}
          </div>
        )}
        {error && <p className="error small">{error}</p>}
        <div className="row">
          <div className="spacer" />
          <button onClick={onClose} disabled={running}>{job?.state === 'done' ? 'Close' : 'Cancel'}</button>
          {job?.state !== 'done' && <button className="primary" onClick={run} disabled={running}>{running ? 'Working…' : 'Run auto edit'}</button>}
        </div>
        {job?.state === 'done' && <p className="small">Applied. Press Undo to go back to how it was.</p>}
      </div>
    </div>
  );
}
