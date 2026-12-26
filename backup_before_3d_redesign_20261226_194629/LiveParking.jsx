import { useEffect, useState } from 'react';
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { Car, CalendarCheck, MousePointerClick, Play, Pause, RotateCcw, CircleCheck } from 'lucide-react';
import { useParking } from '../context/ParkingContext';
import { STATUS, ZONES } from '../data/mockData';
import PageHeader from '../components/PageHeader';
import CctvPanel from '../components/CctvPanel';
import Legend from '../components/Legend';
import ParkingMap from '../components/ParkingMap';

export default function LiveParking() {
  const { slots, selectedId, setSelectedId, simulationRunning, setSimulationRunning, resetDemo, stats, activeAllocation, completeAllocation } = useParking();
  const location = useLocation();
  const [searchParams] = useSearchParams();
  const allocation = location.state?.allocation || activeAllocation;
  const routeSlotId = searchParams.get('slot') || allocation?.slot_id;
  const navigate = useNavigate();
  const [finishing, setFinishing] = useState(false);
  const [finishError, setFinishError] = useState('');
  const liveRouteTarget = slots.find((slot) => slot.id === routeSlotId);
  const slotNumber = Number(String(allocation?.slot_id || '').match(/(\d+)$/)?.[1]) || 1;
  const routeTarget = liveRouteTarget || (allocation?.slot_id ? {
    id: allocation.slot_id,
    zone: allocation.zone || String(allocation.slot_id).match(/^[A-Za-z]+/)?.[0] || 'A',
    number: slotNumber,
    floor: allocation.floor || null,
    row: allocation.row ?? (slotNumber <= 6 ? 0 : 1),
    column: allocation.column ?? (slotNumber - 1) % 6,
    col: allocation.column ?? (slotNumber - 1) % 6,
    status: allocation.status === 'in_use' ? 'occupied' : 'reserved',
  } : null);
  const routeSlots = routeTarget && !liveRouteTarget ? [...slots, routeTarget] : slots;
  const displayedSlot = routeTarget || slots.find((slot) => slot.id === selectedId);
  const displayedFloor = displayedSlot?.floor || ZONES.find((item) => item.id === displayedSlot?.zone)?.label.split(',')[0] || 'Floor not configured';

  useEffect(() => {
    if (routeTarget) setSelectedId(routeTarget.id);
  }, [routeTarget?.id, setSelectedId]);

  const confirmParking = async () => {
    setFinishing(true);
    setFinishError('');
    try {
      const session = await completeAllocation(allocation);
      navigate('/park', { state: { allocation: { ...allocation, status: 'in_use', session_id: session.session_id } } });
    } catch (error) {
      setFinishError(error.message || 'Could not confirm parking. Please retry.');
    } finally {
      setFinishing(false);
    }
  };

  return (
    <>
      <PageHeader title="Live parking" subtitle="Follow your route across the connected parking zones." />
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-cyan-400/20 bg-[#0b1833] p-3">
        <div className="flex items-center gap-3">
          <span className={`relative flex h-3 w-3 ${simulationRunning ? '' : 'opacity-50'}`}>
            <span className={`absolute inline-flex h-full w-full rounded-full ${simulationRunning ? 'animate-ping bg-emerald-400/70' : 'bg-slate-500'}`} />
            <span className={`relative inline-flex h-3 w-3 rounded-full ${simulationRunning ? 'bg-emerald-400' : 'bg-slate-500'}`} />
          </span>
          <div>
            <p className="text-sm font-semibold text-white">{simulationRunning ? 'Demo simulation running' : 'Demo simulation paused'}</p>
            <p className="text-[11px] text-slate-400">Parking slots and vehicle movements are simulated locally. Firebase is not used for parking status.</p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <button className="btn-ghost" onClick={() => setSimulationRunning((running) => !running)}>
            {simulationRunning ? <Pause size={15} /> : <Play size={15} />}
            {simulationRunning ? 'Pause' : 'Resume'}
          </button>
          <button className="btn-ghost" onClick={resetDemo}><RotateCcw size={15} /> Reset demo simulation</button>
        </div>
      </div>
      <div className="mb-4 grid grid-cols-2 gap-2 sm:grid-cols-5">
        <div className="rounded-xl border border-white/10 bg-white/[0.03] p-3"><p className="text-[10px] uppercase tracking-wider text-slate-400">Total bays</p><p className="mt-1 text-xl font-bold">{stats.total}</p></div>
        <div className="rounded-xl border border-emerald-400/20 bg-emerald-400/[0.06] p-3"><p className="text-[10px] uppercase tracking-wider text-emerald-300">Available</p><p className="mt-1 text-xl font-bold">{stats.available}</p></div>
        <div className="rounded-xl border border-red-400/20 bg-red-400/[0.06] p-3"><p className="text-[10px] uppercase tracking-wider text-red-300">Occupied</p><p className="mt-1 text-xl font-bold">{stats.occupied}</p></div>
        <div className="rounded-xl border border-yellow-400/20 bg-yellow-400/[0.06] p-3"><p className="text-[10px] uppercase tracking-wider text-yellow-300">Reserved</p><p className="mt-1 text-xl font-bold">{stats.reserved}</p></div>
        <div className="rounded-xl border border-slate-400/20 bg-slate-400/[0.06] p-3"><p className="text-[10px] uppercase tracking-wider text-slate-300">Offline</p><p className="mt-1 text-xl font-bold">{stats.unknown}</p></div>
      </div>
      <div className="grid gap-4 xl:grid-cols-3">
        <div className="space-y-4 xl:col-span-2">
          <CctvPanel camId="CAM-LIVE" title="All parking zones · live layout">
            <ParkingMap
              slots={routeSlots}
              targetId={routeTarget?.id || selectedId}
              route={allocation?.navigation_route}
              showRoute={Boolean(routeTarget)}
              vehicleRegistration={allocation?.registration_number}
              onSelect={routeTarget ? undefined : setSelectedId}
            />
            {routeTarget && <div className="mt-4 rounded-xl border border-cyan-400/20 bg-cyan-400/[0.04] p-4" aria-live="polite">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wider text-cyan-300">Route from the entrance</p>
                  <p className="mt-1 text-lg font-bold text-white">Slot {routeTarget.id} · Zone {routeTarget.zone}</p>
                  <p className="text-sm text-slate-300">{routeTarget.floor || allocation?.floor || displayedFloor} · {routeTarget.status === 'occupied' || allocation?.status === 'in_use' ? 'Occupied' : 'Reserved'}</p>
                  {allocation?.registration_number && <p className="mt-1 text-sm text-slate-400">Vehicle: {allocation.registration_number} · {allocation.vehicle_type || 'Vehicle'}</p>}
                </div>
                {allocation?.status !== 'in_use' && allocation?.vehicle_id && <button type="button" disabled={finishing} onClick={confirmParking} className="btn-primary justify-center disabled:opacity-50">
                  <CircleCheck size={16} /> {finishing ? 'Confirming…' : "I've parked"}
                </button>}
              </div>
              {allocation?.navigation_route?.steps && <ol className="mt-4 grid gap-2 border-t border-white/10 pt-3 text-xs text-slate-300 sm:grid-cols-2">
                {allocation.navigation_route.steps.map((step, index) => <li key={`${index}-${step}`}>{index + 1}. {step}</li>)}
              </ol>}
              {allocation?.status === 'in_use' && <p className="mt-3 text-sm text-emerald-200">Parking confirmed by stable simulated sensor readings. Timer starts from the server timestamp.</p>}
              {finishError && <p role="alert" className="mt-3 text-sm text-red-300">{finishError}</p>}
              <p className="mt-3 text-xs text-slate-500">The animated marker follows the configured virtual route. Indoor GPS positioning is not enabled.</p>
            </div>}
          </CctvPanel>
          <Legend />
        </div>

        <aside className="card h-fit p-5">
          <h2 className="mb-4 font-semibold">Selected slot</h2>
          {displayedSlot ? (
            <>
              <p className="text-4xl font-bold text-cyan-300">{displayedSlot.id}</p>
              <p className="mt-1 text-sm text-slate-400">{ZONES.find((item) => item.id === displayedSlot.zone)?.name || `Zone ${displayedSlot.zone}`} · {displayedFloor}</p>
              <p className="mt-2 text-sm text-slate-300">Status: <span className="font-semibold">{STATUS[displayedSlot.status]?.label || 'Offline'}</span></p>
              {allocation?.slot_id === displayedSlot.id && <div className="mt-3 rounded-lg border border-cyan-400/20 bg-cyan-400/5 p-3 text-xs text-slate-300">
                <p>Vehicle: <strong className="text-white">{allocation.registration_number || '—'}</strong> · {allocation.vehicle_type || 'Vehicle'}</p>
                <p className="mt-1 text-cyan-200">Your route and destination are highlighted on the live map.</p>
              </div>}
              {displayedSlot.status === 'available' && <div className="mt-5 grid gap-2">
                <button className="btn-primary" onClick={() => navigate('/park')}><Car size={16} /> Park here</button>
                <button className="btn-ghost" onClick={() => navigate('/booking')}><CalendarCheck size={16} /> Reserve this slot</button>
              </div>}
              {!routeTarget && <button className="mt-3 text-xs text-slate-400 hover:text-white" onClick={() => setSelectedId(null)}>Clear selection</button>}
            </>
          ) : (
            <div className="py-6 text-center text-sm text-slate-400">
              <MousePointerClick className="mx-auto mb-3 text-slate-500" />
              No slot selected. Choose an available slot on the map.
            </div>
          )}
        </aside>
      </div>
    </>
  );
}
