import { useEffect, useState } from 'react';
import { Editor } from './Editor';
import { Home } from './Home';

const read = () => decodeURIComponent(location.hash.replace(/^#\/?p\//, '').replace(/^#.*/, ''));

export function App() {
  const [id, setId] = useState(read);
  useEffect(() => {
    const on = () => setId(read());
    window.addEventListener('hashchange', on);
    return () => window.removeEventListener('hashchange', on);
  }, []);
  const open = (pid: string) => (location.hash = `#/p/${encodeURIComponent(pid)}`);
  return id ? <Editor key={id} id={id} onExit={() => (location.hash = '')} /> : <Home onOpen={open} />;
}
