import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Search, SearchX, Navigation, XCircle, CircleCheck, CarFront, ParkingSquare, Layers3 } from 'lucide-react';
import { useParking } from '../context/ParkingContext';
import { STATUS, ZONES } from '../data/mockData';
import { buildIndoorRoute } from '../navigation';
import { formatPlate, normalizePlate } from '../utils';
import PageHeader from '../components/PageHeader';
import ParkingMap from '../components/ParkingMap';
import Legend from '../components/Legend';

export default function FindVehicle() {
  const { slots, activeAllocation, myVehicle, bookings, completeAllocation, leaveAllocation, leaveSlot, clearAllocation, cancelBooking } = useParking();
  const [searchParams, setSearchParams] = useSearchParams();
  const [q, setQ] = useState(searchParams.get('vehicle') || '');
  const [actionError, setActionError] = useState('');
  const [actionMessage, setActionMessage] = useState('');
  const [actionBusy, setActionBusy] = useState(false);
  const [routeVisible, setRouteVisible] = useState(true);
  const plate = normalizePlate(q);

  const locations = useMemo(() => {
    const items = [];
    if (activeAllocation) items.push({ ...activeAllocation, source: 'allocation', session_active: activeAllocation.status === 'in_use' });
    if (myVehicle && !items.some((item) => normalizePlate(item.registration_number) === normalizePlate(myVehicle.number))) {
      items.push({
        registration_number: myVehicle.number, vehicle_type: myVehicle.type,
        slot_id: myVehicle.slotId, status: 'in_use', session_active: true,
        source: 'vehicle', created_at: new Date(myVehicle.since).getTime(),
      });
    }
    for (const booking of bookings.filter((item) => ['active', 'in_use'].includes(item.status))) {
      if (items.some((item) => item.booking_id === booking.booking_id
        || normalizePlate(item.registration_number) === normalizePlate(booking.registration_number))) continue;
      items.push({ ...booking, source: 'booking', slot_id: booking.slot_id || booking.slotId });
    }
    return items.sort((a, b) => (b.created_at || 0) - (a.created_at || 0));
  }, [activeAllocation, myVehicle, bookings]);

  useEffect(() => {
    setQ(searchParams.get('vehicle') || '');
  }, [searchParams]);

  const target = plate
    ? locations.find((item) => normalizePlate(item.registration_number) === plate)
    : locations[0];
  const existingSlot = target && slots.find((item) => item.id === target.slot_id);
  const slotNumber = Number(String(target?.slot_id || '').match(/(\d+)$/)?.[1] || 1);
  const slot = target && (existingSlot || {
    id: target.slot_id, zone: target.zone || String(target.slot_id || '').match(/^[A-Za-z]+/)?.[0],
    number: slotNumber, row: target.row ?? (slotNumber <= 6 ? 0 : 1),
    column: target.column ?? (slotNumber - 1) % 6, col: target.column ?? (slotNumber - 1) % 6,
    floor: target.floor, status: ['parked', 'in_use'].includes(target.status) ? 'occupied' : 'reserved',
  });
  const zone = slot && (ZONES.find((item) => item.id === slot.zone) || { id: slot.zone, name: `Zone ${slot.zone}`, label: 'Floor not configured' });
  const route = target?.navigation_route || buildIndoorRoute(slot);
  const steps = route?.steps || [];
  const routeAvailable = Boolean(route?.points?.length && steps.length);
  const routeSlots = slots.some((item) => item.id === slot?.id) || !slot ? slots : [...slots, slot];
  const activeCount = bookings.filter((booking) => ['active', 'in_use'].includes(booking.status)).length;
  const statusLabel = STATUS[slot?.status]?.label || 'Offline';

  useEffect(() => {
    setRouteVisible(Boolean(target));
  }, [target?.booking_id, target?.slot_id]);

  const runVehicleAction = async (action) => {
    if (!target) return;
    setActionBusy(true); setActionError(''); setActionMessage('');
    try {
      if (action === 'park' && target.source === 'allocation') {
        await completeAllocation(target);
        setActionMessage('Demo parking confirmed. The slot is now marked occupied.');
      } else if (action === 'leave' && target.source === 'allocation') {
        await leaveAllocation(target);
        setActionMessage('Demo parking session completed and the slot has been released.');
      } else if (action === 'leave' && target.source === 'vehicle') {
        leaveSlot();
        setActionMessage('Demo parking session completed and the slot has been released.');
      } else if (action === 'release' && target.source === 'allocation') {
        clearAllocation(target.booking_id);
        setActionMessage('Demo reservation cancelled and the slot has been released.');
      } else if (action === 'release' && target.source === 'booking') {
        cancelBooking(target.booking_id || target.id);
        setActionMessage('Demo reservation cancelled and the slot has been released.');
      }
    } catch (error) { setActionError(error.message || 'Could not update the demo parking session.'); }
    finally { setActionBusy(false); }
  };

  return (
    <>
      <PageHeader title="Find my vehicle" subtitle="Find your demo reservation or parked vehicle and follow its indoor route." />
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-cyan-400/20 bg-gradient-to-r from-cyan-400/10 to-blue-500/5 p-4">
        <div><p className="text-xs uppercase tracking-wider text-slate-400">Demo active booking limit: 10</p><p className="mt-1 text-xl font-bold text-cyan-200">{activeCount}/10 Active Bookings</p></div>
        <p className="text-xs text-slate-400">Demo vehicle and reservation data stays in this browser.</p>
      </div>

      <label className="relative mb-6 block max-w-xl">
        <Search size={17} className="absolute left-3 top-3.5 text-slate-500" />
        <input className="input pl-10" placeholder="Search vehicle registration number" value={q}
          onChange={(event) => { const value = event.target.value.toUpperCase(); setQ(value); setSearchParams(value ? { vehicle: value } : {}); }} aria-label="Vehicle registration number" />
      </label>

      {!slot ? (
        <div className="card flex flex-col items-center gap-3 p-10 text-center">
          <SearchX size={34} className="text-slate-500" />
          <p className="text-slate-300">{plate ? 'No active demo reservation or parked vehicle matched that registration.' : "You don't have a current demo reservation or parked vehicle yet."}</p>
          <Link to="/allocate" className="btn-primary">Choose Auto Park or Manual Park</Link>
        </div>
      ) : (
        <div className="space-y-4">
          <section className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {[[Layers3, 'Floor', target.floor || slot.floor || zone.label.split(',')[0]], [ParkingSquare, 'Zone', zone.name], [Navigation, 'Slot', slot.id], [CarFront, 'Vehicle', target.vehicle_type || 'Type unavailable']].map(([Icon, label, value]) => (
              <div key={label} className="card group rounded-2xl border border-cyan-400/10 bg-gradient-to-br from-white/[0.06] to-cyan-400/[0.02] p-4 transition hover:border-cyan-300/30">
                <Icon size={17} className="mb-3 text-cyan-300" /><p className="text-xs text-slate-400">{label}</p><p className="mt-1 text-lg font-bold text-cyan-100">{value}</p>
              </div>
            ))}
          </section>

          <section className="card overflow-hidden rounded-2xl border border-cyan-400/15 bg-[#071127]/90 p-4 sm:p-5">
            <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
              <div><p className="text-xs uppercase tracking-wider text-cyan-300">Assigned demo vehicle</p><h2 className="mt-1 text-2xl font-bold text-white">{formatPlate(target.registration_number)}</h2><p className="mt-1 text-sm text-slate-400">{zone.name} · {target.floor || slot.floor || zone.label.split(',')[0]} · {slot.id}</p></div>
              <span className={`rounded-full border px-3 py-1.5 text-xs font-semibold ${statusLabel === 'Occupied' ? 'border-red-400/30 bg-red-400/10 text-red-200' : statusLabel === 'Reserved' ? 'border-amber-300/30 bg-amber-300/10 text-amber-100' : statusLabel === 'Available' ? 'border-emerald-400/30 bg-emerald-400/10 text-emerald-100' : 'border-slate-400/30 bg-slate-400/10 text-slate-200'}`}>{statusLabel}</span>
            </div>
            <ParkingMap slots={routeSlots} targetId={slot.id} route={route} showRoute={routeVisible} routeRequired vehicleRegistration={target.registration_number} />
            <div className="mt-3"><Legend /></div>
            <div className="mt-4 flex flex-wrap gap-2">
              {routeAvailable && <button type="button" className="btn-primary" onClick={() => setRouteVisible((visible) => !visible)}><Navigation size={16} /> {routeVisible ? 'Hide Route' : 'Show Indoor Route'}</button>}
              {target.status === 'active' && target.source === 'allocation' && <button type="button" className="btn-ghost" disabled={actionBusy} onClick={() => runVehicleAction('park')}><CircleCheck size={16} /> {actionBusy ? 'Updating…' : 'Confirm vehicle is parked'}</button>}
              {target.status === 'active' && target.booking_id && <button type="button" className="btn-ghost" disabled={actionBusy} onClick={() => runVehicleAction('release')}><XCircle size={16} /> Cancel reservation</button>}
              {target.session_active && <button type="button" className="btn-ghost" disabled={actionBusy} onClick={() => runVehicleAction('leave')}><XCircle size={16} /> {actionBusy ? 'Updating…' : 'Complete parking session'}</button>}
            </div>
            {!routeAvailable && <p className="mt-3 text-sm text-amber-200">Route is unavailable because this demo slot has no configured layout.</p>}
            {target.status === 'active' && <p className="mt-3 text-xs text-slate-400">Confirm after the demo vehicle reaches the bay. This changes only local demo state.</p>}
            {actionMessage && <p role="status" className="mt-3 text-sm text-emerald-300">{actionMessage}</p>}
            {actionError && <p role="alert" className="mt-3 text-sm text-red-300">{actionError}</p>}
            {routeVisible && <ol className="mt-5 grid gap-2 border-t border-white/10 pt-4 text-sm text-slate-300 sm:grid-cols-2">
              {steps.map((step, index) => <li key={`${index}-${step}`} className="flex gap-3"><span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-cyan-400/15 text-xs font-bold text-cyan-200">{index + 1}</span>{step}</li>)}
            </ol>}
          </section>
        </div>
      )}
    </>
  );
}
