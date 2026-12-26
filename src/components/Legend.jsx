import { STATUS } from '../data/mockData';

export default function Legend() {
  return (
    <div className="flex flex-wrap gap-x-5 gap-y-2 text-xs text-slate-300">
      {Object.values(STATUS).map((s) => (
        <span key={s.label} className="flex items-center gap-2"><span className={`h-3 w-3 rounded ${s.dot}`} />{s.label}</span>
      ))}
    </div>
  );
}
