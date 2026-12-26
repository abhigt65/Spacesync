import { Car, LogOut, CalendarCheck, XCircle } from 'lucide-react';
import { timeAgo } from '../utils';

const META = {
  parked: { icon: Car, cls: 'text-cyan-300 bg-cyan-400/10' },
  left: { icon: LogOut, cls: 'text-slate-300 bg-white/5' },
  reserved: { icon: CalendarCheck, cls: 'text-yellow-300 bg-yellow-400/10' },
  cancelled: { icon: XCircle, cls: 'text-red-300 bg-red-400/10' },
};

export default function ActivityList({ items, limit }) {
  const list = limit ? items.slice(0, limit) : items;
  if (!list.length) return <p className="text-sm text-slate-400">No activity yet.</p>;
  return (
    <ul className="divide-y divide-white/5">
      {list.map((a) => {
        const { icon: Icon, cls } = META[a.type];
        return (
          <li key={a.id} className="flex items-center gap-3 py-3">
            <span className={`rounded-lg p-2 ${cls}`}><Icon size={16} /></span>
            <span className="flex-1 text-sm">{a.text}</span>
            <span className="whitespace-nowrap text-xs text-slate-500">{timeAgo(a.time)}</span>
          </li>
        );
      })}
    </ul>
  );
}
