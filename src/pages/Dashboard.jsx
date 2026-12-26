import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ParkingSquare, CircleCheck, Car, CalendarClock, Video, RotateCcw, ArrowRight } from 'lucide-react';
import { useParking } from '../context/ParkingContext';
import { ZONES, STATUS } from '../data/mockData';
import PageHeader from '../components/PageHeader';
import StatCard from '../components/StatCard';
import ActivityList from '../components/ActivityList';
import Legend from '../components/Legend';
import { demoFetch } from '../api';

export default function Dashboard() {
  const { stats, slots, activity, bookings, activeAllocation, resetDemo } = useParking();
  const [workflowState, setWorkflowState] = useState(null);
  const [clock, setClock] = useState(Date.now());
  useEffect(() => {
    let alive = true;
    const refresh = () => demoFetch('/state').then((state) => { if (alive) setWorkflowState(state); }).catch(() => {});
    refresh();
    const poll = setInterval(refresh, 5000);
    const tick = setInterval(() => setClock(Date.now()), 1000);
    return () => { alive = false; clearInterval(poll); clearInterval(tick); };
  }, []);
  const elapsed = activeAllocation?.parking_started_at ? Math.max(0, clock - activeAllocation.parking_started_at) : null;
  const elapsedLabel = elapsed === null ? 'Not started' : `${Math.floor(elapsed / 60000)}m ${Math.floor((elapsed % 60000) / 1000)}s`;
  const activeBookings = bookings.filter((booking) => ['active', 'in_use'].includes(booking.status)).length;
  return (
    <>
      <PageHeader title="Dashboard" subtitle="Demo overview of all parking zones"
        action={
          <div className="flex gap-2">
            <button onClick={resetDemo} className="btn-ghost"><RotateCcw size={16} /> Reset demo</button>
            <Link to="/live" className="btn-primary"><Video size={16} /> Open live view</Link>
          </div>
        } />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <StatCard label="Total spaces" value={stats.total} icon={ParkingSquare} />
        <StatCard label="Available" value={stats.available} icon={CircleCheck} tone="green" />
        <StatCard label="Occupied" value={stats.occupied} icon={Car} tone="red" />
        <StatCard label="Reserved" value={stats.reserved} icon={CalendarClock} tone="yellow" />
        <StatCard label="Active bookings" value={`${activeBookings}/10`} icon={CalendarClock} tone="cyan" />
      </div>

      <section className="card mt-4 grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-4" aria-label="Demo workflow status">
        <div><p className="text-xs text-slate-400">Entry detections (Demo)</p><p className="mt-1 font-semibold text-cyan-200">{workflowState?.vehicles_detected ?? '—'}</p></div>
        <div><p className="text-xs text-slate-400">Camera / sensors</p><p className="mt-1 font-semibold text-cyan-200">Simulated</p></div>
        <div><p className="text-xs text-slate-400">Parking timer</p><p className="mt-1 font-semibold text-cyan-200">{elapsedLabel}</p></div>
        <div><p className="text-xs text-slate-400">Demo workflow sessions</p><p className="mt-1 font-semibold text-cyan-200">{workflowState?.active_sessions ?? 0} active · {workflowState?.completed_sessions ?? 0} completed</p></div>
      </section>

      <div className="mt-6 grid gap-3 sm:grid-cols-2">
      <Link to="/allocate?mode=auto" className="group flex min-h-24 items-center justify-between rounded-2xl border border-cyan-300/30 bg-gradient-to-r from-cyan-400 to-cyan-300 px-6 py-5 text-navy-900 shadow-lg shadow-cyan-950/20 transition hover:-translate-y-0.5 hover:shadow-cyan-900/30 sm:px-8">
        <span className="flex items-center gap-4">
          <span className="grid h-14 w-14 place-items-center rounded-2xl bg-navy-900/10"><Car size={30} /></span>
          <span>
            <span className="block text-2xl font-extrabold sm:text-3xl">Auto Park</span>
            <span className="mt-0.5 block text-sm font-medium text-navy-900/75">Reserve the nearest available slot</span>
          </span>
        </span>
        <ArrowRight size={28} className="transition-transform group-hover:translate-x-1" />
      </Link>
      <Link to="/live" className="group flex min-h-24 items-center justify-between rounded-2xl border border-cyan-300/30 bg-gradient-to-r from-cyan-400 to-cyan-300 px-6 py-5 text-navy-900 shadow-lg shadow-cyan-950/20 transition hover:-translate-y-0.5 hover:shadow-cyan-900/30 sm:px-8">
        <span className="flex items-center gap-4">
          <span className="grid h-14 w-14 place-items-center rounded-2xl bg-navy-900/10"><ParkingSquare size={30} /></span>
          <span>
            <span className="block text-2xl font-extrabold sm:text-3xl">Park</span>
            <span className="mt-0.5 block text-sm font-medium text-navy-900/75">Find an available space in live parking</span>
          </span>
        </span>
        <ArrowRight size={28} className="transition-transform group-hover:translate-x-1" />
      </Link>
      </div>

      <div className="mt-6 grid gap-4 lg:grid-cols-3">
        <section className="card p-5 lg:col-span-2">
          <h2 className="mb-4 font-semibold">Occupancy by zone</h2>
          <div className="space-y-5">
            {ZONES.map((z) => {
              const zs = slots.filter((s) => s.zone === z.id);
              return (
                <div key={z.id}>
                  <div className="mb-1.5 flex justify-between text-sm">
                    <span>{z.name} <span className="text-slate-500">· {z.label}</span></span>
                    <span className="text-slate-400">{zs.filter((s) => s.status === 'available').length} free</span>
                  </div>
                  <div className="flex h-3 overflow-hidden rounded-full bg-white/5">
                    {Object.keys(STATUS).map((k) => (
                      <div key={k} className={STATUS[k].bar} style={{ width: `${(zs.filter((s) => s.status === k).length / zs.length) * 100}%` }} />
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
          <div className="mt-6"><Legend /></div>
        </section>

        <section className="card p-5">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="font-semibold">Demo activity</h2>
            <Link to="/activity" className="text-xs text-cyan-300 hover:underline">View all</Link>
          </div>
          <ActivityList items={activity} limit={6} />
        </section>
      </div>
    </>
  );
}
