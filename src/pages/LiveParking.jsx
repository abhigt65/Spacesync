import { useState } from 'react';
import { Link, useLocation, useSearchParams } from 'react-router-dom';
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

  const confirm = async () => {
    setBusy(true); setError('');
    try { await completeAllocation(allocation); } catch (e) { setError(e.message); } finally { setBusy(false); }
  };

  return (
    <>
      <PageHeader title="Live parking"
        subtitle={site.mode === 'demo' ? 'Simulated data. Nothing here comes from a camera or sensor.' : 'Slot records from the parking database.'}
        action={site.mode === 'demo' && (
          <div className="flex gap-2">
            <button className="btn-ghost" onClick={() => setSimulationRunning((v) => !v)}>{simulationRunning ? 'Pause simulation' : 'Resume simulation'}</button>
            <button className="btn-ghost" onClick={resetDemo}>Reset demo</button>
          </div>
        )} />
      {site.error && <p role="alert" className="notice">{site.error}</p>}
      <div className="grid gap-6 xl:grid-cols-[1fr_18rem]">
        <div className="stage"><IsoGarage slots={site.slots} selectedId={picked} targetId={target} onSelect={setPicked} /></div>
        <aside className="space-y-8">
          <section aria-live="polite">
            <h2 className="section">{slot ? `Slot ${slot.id}` : 'Slot details'}</h2>
            {!slot ? <p className="text-sm text-slate-400">Select a slot in the garage.</p> : (
              <div className="space-y-2 text-sm">
                <p style={{ color: BAY[slot.status].color }}>{BAY[slot.status].label}</p>
                <p className="text-slate-400">Zone {slot.zone}{slot.floor ? `, ${slot.floor}` : ''}</p>
                {slot.vehicle && <p>{formatPlate(slot.vehicle)}</p>}
                {site.mode === 'demo' && slot.status === 'available' && (
                  <p className="flex gap-2 pt-2"><Link className="btn-primary" to="/park">Park here</Link><Link className="btn-ghost" to="/booking">Reserve</Link></p>
                )}
                {allocation?.slot_id === slot.id && allocation.status !== 'in_use' && allocation.vehicle_id && (
                  <button className="btn-primary" disabled={busy} onClick={confirm}>{busy ? 'Confirming…' : 'I’ve parked'}</button>
                )}
                {error && <p role="alert" className="text-red-300">{error}</p>}
              </div>
            )}
          </section>
          <section><h2 className="section">Cameras and sensors</h2><Devices site={site} /></section>
        </aside>
      </div>
    </>
  );
}
