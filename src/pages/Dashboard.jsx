import { Link } from 'react-router-dom';
import { ArrowUpRight, CarFront, CircleParking, Activity, ShieldCheck, RadioTower } from 'lucide-react';
import { BAY, useSite } from '../site';
import PageHeader from '../components/PageHeader';
import Devices from '../components/Devices';
import Events from '../components/Events';

export default function Dashboard() {
  const site = useSite();
  const count = (list, status) => list.filter((s) => s.status === status).length;
  const zones = [...new Set(site.slots.map((s) => s.zone).filter(Boolean))].sort();
  const available = count(site.slots, 'available');
  const occupied = site.slots.filter((s) => s.full || s.status === 'occupied').length;
  const reserved = count(site.slots, 'reserved');
  const check = count(site.slots, 'attention');
  const figures = [
    { label: 'Total parking slots', value: site.slots.length, icon: CircleParking, tone: 'text-cyan-300', detail: 'Across all zones' },
    { label: 'Available now', value: available, icon: CarFront, tone: 'text-emerald-300', detail: 'Ready for parking' },
    { label: 'Currently occupied', value: occupied, icon: Activity, tone: 'text-rose-300', detail: 'Vehicles detected' },
    { label: 'Reserved slots', value: reserved, icon: ShieldCheck, tone: 'text-amber-300', detail: 'Held for bookings' },
  ];

  return (
    <div className="space-y-7">
      <PageHeader title="Dashboard" subtitle="A clear overview of your SpaceSync parking facility."
        action={<Link to="/live" className="btn-primary">Open live parking <ArrowUpRight size={16} /></Link>} />
      {site.error && <p role="alert" className="notice">{site.error}</p>}

      <section className="grid gap-4 sm:grid-cols-2 2xl:grid-cols-4" aria-label="Parking summary">
        {figures.map(({ label, value, icon: Icon, tone, detail }) => (
          <article key={label} className="card relative overflow-hidden p-5">
            <div className="mb-5 flex items-center justify-between">
              <p className="text-sm text-slate-400">{label}</p>
              <span className={`rounded-xl bg-white/5 p-2 ${tone}`}><Icon size={20} /></span>
            </div>
            <p className="text-3xl font-semibold tracking-tight tabular-nums">{site.error ? '—' : value}</p>
            <p className="mt-1 text-xs text-slate-500">{detail}</p>
            <div className="absolute -bottom-8 -right-5 h-24 w-24 rounded-full border border-white/5" />
          </article>
        ))}
      </section>

      {check > 0 && <p className="notice">{check} slot{check === 1 ? ' needs' : 's need'} verification. <Link to="/live" className="underline">Review live parking</Link></p>}

      <section>
        <div className="mb-4 flex items-end justify-between gap-3">
          <div><h2 className="text-lg font-semibold">Zone availability</h2><p className="mt-1 text-sm text-slate-400">Live slot counts for every configured zone.</p></div>
          <span className="text-xs text-slate-500">{zones.length} zones</span>
        </div>
        {zones.length ? <div className="grid gap-4 xl:grid-cols-3">
          {zones.map((z, i) => {
            const list = site.slots.filter((s) => s.zone === z);
            const free = count(list, 'available');
            const percent = list.length ? Math.round(free / list.length * 100) : 0;
            const accent = ['#22d3ee', '#a78bfa', '#34d399'][i % 3];
            return <Link to="/live" key={z} className="card group p-5 transition hover:border-cyan-300/40 hover:bg-white/[0.04]">
              <div className="flex items-start justify-between">
                <div><p className="text-xs font-semibold uppercase tracking-[.18em] text-slate-500">Parking zone</p><h3 className="mt-1 text-xl font-semibold">Zone {z}</h3><p className="text-sm text-slate-400">{list[0]?.floor || `Area ${i + 1}`}</p></div>
                <span className="rounded-xl p-3" style={{ color: accent, background: `${accent}18` }}><CircleParking size={22} /></span>
              </div>
              <div className="mt-6 flex items-end justify-between"><p><strong className="text-3xl tabular-nums">{site.error ? '—' : free}</strong><span className="ml-2 text-sm text-slate-400">/ {list.length} free</span></p><span className="text-sm font-semibold" style={{ color: accent }}>{percent}%</span></div>
              <div className="mt-3 h-2 overflow-hidden rounded-full bg-white/10"><div className="h-full rounded-full transition-all" style={{ width: `${percent}%`, background: accent }} /></div>
              <div className="mt-4 flex flex-wrap gap-3 text-xs text-slate-400"><span>{count(list, 'occupied')} occupied</span><span>{count(list, 'reserved')} reserved</span><span>{count(list, 'attention')} check</span></div>
              <p className="mt-5 flex items-center gap-1 text-sm font-medium text-cyan-300">View zone <ArrowUpRight size={15} className="transition group-hover:translate-x-0.5 group-hover:-translate-y-0.5" /></p>
            </Link>;
          })}
        </div> : <div className="card p-6 text-sm text-slate-400">No zone data is currently available.</div>}
      </section>

      <div className="grid gap-5 xl:grid-cols-[1.1fr_.9fr]">
        <section className="card p-5">
          <div className="mb-5 flex items-center justify-between"><div><h2 className="font-semibold">Parking overview</h2><p className="mt-1 text-xs text-slate-400">Available and occupied slots by zone</p></div><Activity className="text-cyan-300" size={20} /></div>
          <div className="space-y-5">
            {zones.map((z) => {
              const list = site.slots.filter((s) => s.zone === z);
              const free = count(list, 'available');
              const used = list.length - free;
              return <div key={z}>
                <div className="mb-2 flex justify-between text-sm"><span>Zone {z}</span><span className="text-slate-400">{free} free · {used} in use / held</span></div>
                <div className="flex h-3 overflow-hidden rounded-full bg-white/10"><div style={{ width: `${list.length ? free / list.length * 100 : 0}%` }} className="bg-cyan-400" /><div style={{ width: `${list.length ? used / list.length * 100 : 0}%` }} className="bg-indigo-400" /></div>
              </div>;
            })}
            {!zones.length && <p className="text-sm text-slate-500">Zone statistics will appear when slot data is available.</p>}
          </div>
          <div className="mt-6 flex gap-4 text-xs text-slate-400"><span className="flex items-center gap-2"><i className="h-2 w-2 rounded-full bg-cyan-400" />Available</span><span className="flex items-center gap-2"><i className="h-2 w-2 rounded-full bg-indigo-400" />Occupied / reserved</span></div>
        </section>
        <section className="card p-5">
          <div className="mb-4 flex items-center gap-2"><RadioTower size={19} className="text-emerald-300" /><h2 className="font-semibold">System status</h2></div>
          <div className="mb-4 flex items-center justify-between rounded-xl border border-white/5 bg-white/[0.03] p-3"><span className="text-sm text-slate-300">Connection mode</span><span className="rounded-full bg-emerald-400/10 px-3 py-1 text-xs font-semibold text-emerald-300">{site.mode || 'Checking'}</span></div>
          <Devices site={site} />
          <div className="mt-4 grid grid-cols-2 gap-3">
            <div className="rounded-xl bg-white/[0.03] p-3"><p className="text-xs text-slate-500">Active vehicles</p><p className="mt-1 text-2xl font-semibold">{site.error ? '—' : site.active ?? '—'}</p></div>
            <div className="rounded-xl bg-white/[0.03] p-3"><p className="text-xs text-slate-500">Needs verification</p><p className="mt-1 text-2xl font-semibold">{site.error ? '—' : check}</p></div>
          </div>
        </section>
      </div>
      <section className="card p-5"><div className="mb-4 flex items-center justify-between"><h2 className="font-semibold">Recent activity</h2><Link to="/live" className="text-sm text-cyan-300 hover:text-cyan-200">View live parking →</Link></div><Events items={site.activity.slice(0, 8)} /></section>
    </div>
  );
}
