import { useState } from 'react';
import { Link, useLocation, useSearchParams } from 'react-router-dom';
import { Activity, ArrowUpRight, CarFront, CircleParking } from 'lucide-react';
import { useParking } from '../context/ParkingContext';
import { BAY, useSite } from '../site';
import { formatPlate } from '../utils';
import PageHeader from '../components/PageHeader';
import IsoGarage from '../components/IsoGarage';
import Devices from '../components/Devices';

export default function LiveParking() {
  const site = useSite();
  const { activeAllocation, completeAllocation, resetDemo, simulationRunning, setSimulationRunning } = useParking();
  const location = useLocation();
  const [params] = useSearchParams();
  const allocation = site.mode === 'demo' ? location.state?.allocation || activeAllocation : null;
  const [picked, setPicked] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const target = params.get('slot') || allocation?.slot_id;
  const slot = site.slots.find((s) => s.id === (picked || target));
  const zones = [...new Set(site.slots.map((s) => s.zone).filter(Boolean))].sort();
  const zoneSummary = zones.map((zone) => {
    const items = site.slots.filter((s) => s.zone === zone);
    return { zone, total: items.length, free: items.filter((s) => s.status === 'available').length,
      occupied: items.filter((s) => s.status === 'occupied' || s.full).length,
      reserved: items.filter((s) => s.status === 'reserved').length };
  });

  const confirm = async () => {
    setBusy(true); setError('');
    try { await completeAllocation(allocation); } catch (e) { setError(e.message); } finally { setBusy(false); }
  };

  return (
    <div className="space-y-6">
      <PageHeader title="Live parking" subtitle={site.mode === 'demo' ? 'Interactive parking simulation · not a physical camera feed' : 'Parking slot records from the connected facility database.'}
        action={site.mode === 'demo' && <div className="flex flex-wrap gap-2"><button className="btn-ghost" onClick={() => setSimulationRunning((v) => !v)}>{simulationRunning ? 'Pause simulation' : 'Resume simulation'}</button><button className="btn-ghost" onClick={resetDemo}>Reset demo</button></div>} />
      {site.error && <p role="alert" className="notice">{site.error}</p>}

      <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3" aria-label="Zone status">
        {zoneSummary.map((z, i) => <article key={z.zone} className="card flex items-center gap-4 p-4">
          <span className={`rounded-xl p-3 ${['bg-cyan-400/10 text-cyan-300','bg-violet-400/10 text-violet-300','bg-emerald-400/10 text-emerald-300'][i % 3]}`}><CircleParking size={22} /></span>
          <div className="min-w-0 flex-1"><div className="flex items-center justify-between gap-2"><h2 className="font-semibold">Zone {z.zone}</h2><span className="text-xs text-slate-400">{z.total} slots</span></div><div className="mt-2 flex gap-3 text-xs"><span className="text-emerald-300">{z.free} free</span><span className="text-rose-300">{z.occupied} occupied</span><span className="text-amber-300">{z.reserved} reserved</span></div><div className="mt-2 h-1.5 overflow-hidden rounded-full bg-white/10"><div className="h-full rounded-full bg-emerald-400" style={{ width: `${z.total ? z.free / z.total * 100 : 0}%` }} /></div></div>
        </article>)}
        {!zoneSummary.length && <div className="card p-4 text-sm text-slate-400 sm:col-span-2 xl:col-span-3">No zone records received. Check the facility status response and connection mode.</div>}
      </section>

      <div className="grid gap-5 2xl:grid-cols-[minmax(0,1fr)_19rem]">
        <section className="stage min-w-0 border border-white/10 p-3 sm:p-5">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3"><div><h2 className="text-base font-semibold">3D facility view</h2><p className="mt-1 text-xs text-slate-400">All configured zones are displayed together. Select a slot to inspect it.</p></div><span className="flex items-center gap-2 rounded-full border border-emerald-400/20 bg-emerald-400/10 px-3 py-1.5 text-xs text-emerald-300"><i className="h-2 w-2 animate-pulse rounded-full bg-emerald-400" />{site.mode === 'demo' ? 'Demo simulation' : 'Database view'}</span></div>
          <div className="min-h-64 rounded-xl border border-white/5 bg-[#080f1e]/70 p-2 sm:p-4"><IsoGarage slots={site.slots} selectedId={picked} targetId={target} onSelect={setPicked} /></div>
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3 text-xs text-slate-400"><span>{site.slots.length} slot records · {zones.length} zones</span><span className="flex items-center gap-2"><Activity size={14} className="text-cyan-300" />{site.mode === 'demo' ? 'Simulated updates' : 'Database status'}</span></div>
        </section>

        <aside className="space-y-5">
          <section className="card p-5" aria-live="polite"><div className="mb-4 flex items-center gap-2"><CarFront size={19} className="text-cyan-300" /><h2 className="font-semibold">Selected slot</h2></div>
            {!slot ? <p className="text-sm text-slate-400">Select any parking bay in the 3D view to see its status and vehicle details.</p> : <div className="space-y-3">
              <div className="flex items-center justify-between"><p className="text-2xl font-semibold">{slot.id}</p><span className="rounded-full px-3 py-1 text-xs font-semibold" style={{ color: BAY[slot.status]?.color, background: `${BAY[slot.status]?.color || '#64748b'}18` }}>{BAY[slot.status]?.label || 'Unknown'}</span></div>
              <p className="text-sm text-slate-400">Zone {slot.zone}{slot.floor ? ` · ${slot.floor}` : ''}</p>
              {slot.vehicle && <p className="rounded-lg bg-white/[0.04] p-3 text-sm">Vehicle: <strong>{formatPlate(slot.vehicle)}</strong></p>}
              {site.mode === 'demo' && slot.status === 'available' && <div className="flex flex-wrap gap-2 pt-1"><Link className="btn-primary" to="/park">Park here <ArrowUpRight size={15} /></Link><Link className="btn-ghost" to="/booking">Reserve</Link></div>}
              {allocation?.slot_id === slot.id && allocation.status !== 'in_use' && allocation.vehicle_id && <button className="btn-primary w-full" disabled={busy} onClick={confirm}>{busy ? 'Confirming…' : 'I’ve parked'}</button>}
              {error && <p role="alert" className="text-sm text-red-300">{error}</p>}
            </div>}
          </section>
          <section className="card p-5"><h2 className="mb-4 font-semibold">Cameras and sensors</h2><Devices site={site} /></section>
          <section className="card p-5"><h2 className="mb-2 font-semibold">Quick actions</h2><div className="grid gap-2"><Link to="/park" className="btn-primary w-full">Auto / manual park <ArrowUpRight size={15} /></Link><Link to="/vehicles" className="btn-ghost w-full">My vehicles</Link></div></section>
        </aside>
      </div>
    </div>
  );
}
