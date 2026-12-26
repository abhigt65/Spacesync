import { useEffect, useState } from 'react';

/** A simulated CCTV-style frame (grid, scan line, REC dot, clock). Wrap any content inside it. */
export default function CctvPanel({ camId, title, children }) {
  const [now, setNow] = useState(new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(t);
  }, []);
  const corner = 'absolute h-4 w-4 border-cyan-300';
  return (
    <div className="relative overflow-hidden rounded-2xl border border-cyan-400/30 bg-[#050b1e] p-4 shadow-[0_0_40px_-12px_rgba(34,211,238,0.5)] sm:p-6">
      <div className="cctv-grid pointer-events-none absolute inset-0" />
      <div className="cctv-scan pointer-events-none absolute inset-x-0 h-16" />
      <span className={`${corner} left-2 top-2 border-l-2 border-t-2`} />
      <span className={`${corner} right-2 top-2 border-r-2 border-t-2`} />
      <span className={`${corner} bottom-2 left-2 border-b-2 border-l-2`} />
      <span className={`${corner} bottom-2 right-2 border-b-2 border-r-2`} />

      <div className="relative mb-4 flex items-center justify-between font-mono text-xs text-cyan-300">
        <span className="flex items-center gap-2"><span className="h-2 w-2 animate-pulse rounded-full bg-red-500" />REC {camId}</span>
        <span className="hidden sm:inline">{title}</span>
        <span>{now.toLocaleTimeString()}</span>
      </div>
      <div className="relative">{children}</div>
      <p className="relative mt-4 font-mono text-[10px] text-slate-500">Simulated view. Not real camera footage.</p>
    </div>
  );
}
