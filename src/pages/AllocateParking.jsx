import { useEffect, useRef, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { AlertCircle, ArrowRight, Car, CheckCircle2, CircleParking } from 'lucide-react';
import { useParking } from '../context/ParkingContext';
import { ZONES } from '../data/mockData';
import { buildIndoorRoute } from '../navigation';
import PageHeader from '../components/PageHeader';
import CctvPanel from '../components/CctvPanel';
import SlotGrid from '../components/SlotGrid';
import { demoFetch } from '../api';

const DEFAULT_FACILITY_ID = import.meta.env.VITE_FACILITY_ID || 'MALL-01';

function floorName(slot) {
  if (slot.floor) return slot.floor;
  return ZONES.find((zone) => zone.id === slot.zone)?.label.split(',')[0] || 'Floor not configured';
}

export default function AllocateParking() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const { slots, applyAllocation } = useParking();
  const facilityId = searchParams.get('facility_id') || DEFAULT_FACILITY_ID;
  const [registration, setRegistration] = useState('');
  const [vehicleType, setVehicleType] = useState('car');
  const [busy, setBusy] = useState(false);
  const [manualOpen, setManualOpen] = useState(false);
  const [manualDetailsOpen, setManualDetailsOpen] = useState(false);
  const [manualZone, setManualZone] = useState('A');
  const [selectedSlot, setSelectedSlot] = useState('');
  const [error, setError] = useState('');
  const consumedToken = useRef('');
  const entryToken = searchParams.get('entry_token');

  const finishAllocation = (session, slot, method) => {
    const allocation = {
      booking_id: session.session_id, vehicle_id: session.session_id,
      facility_id: facilityId, slot_id: session.slot_id, zone: slot?.zone || session.slot_id[0],
      floor: slot?.floor || floorName(slot || {}), row: slot?.row, column: slot?.column ?? slot?.col,
      registration_number: session.registration_number, vehicle_type: session.vehicle_type,
      status: 'active', session_id: session.session_id, allocation_method: method,
      created_at: session.reservation_timestamp, expires_at: session.reserved_until,
      navigation_route: buildIndoorRoute(slot || { id: session.slot_id, zone: session.slot_id[0] }),
    };
    applyAllocation(allocation);
    if (method === 'qr_auto') {
      // The QR scan is a driver journey: keep it inside this app, but do not send
      // customers to the staff Live Parking screen.
      localStorage.setItem('spacesync-customer-parking', JSON.stringify({
        ...allocation, actual_slot_id: null, verification_status: 'waiting_for_parking',
        saved_at: Date.now(),
      }));
      navigate('/customer/session', { replace: true });
      return;
    }
    navigate(`/live?slot=${encodeURIComponent(allocation.slot_id)}`, { state: { allocation }, replace: true });
  };

  useEffect(() => {
    if (!entryToken || consumedToken.current === entryToken) return;
    consumedToken.current = entryToken;
    let requestId;
    const init = async () => {
      setBusy(true); setError('');
      try {
        const key = `parkvision-qr-request-${entryToken}`;
        requestId = sessionStorage.getItem(key);
        if (!requestId) { requestId = crypto.randomUUID(); sessionStorage.setItem(key, requestId); }
        const candidates = slots.filter((slot) => slot.status === 'available').map((slot) => {
          const route = buildIndoorRoute(slot);
          return route ? { slot_id: slot.id, distance_units: route.distance_units } : null;
        }).filter(Boolean).sort((a, b) => a.distance_units - b.distance_units);
        const session = await demoFetch('/qr/consume', { method: 'POST', body: JSON.stringify({ token: entryToken, request_id: requestId, candidates }) });
        finishAllocation(session, slots.find((slot) => slot.id === session.slot_id), 'qr_auto');
      } catch (e) { setError(e.message || 'The Demo QR could not be verified.'); }
      finally { setBusy(false); }
    };
    init();
  }, [entryToken, slots]);

  const validateDetails = () => {
    const plate = registration.replace(/[\s-]/g, '').toUpperCase();
    if (!/^[A-Z0-9]{4,15}$/.test(plate)) throw new Error('Enter a vehicle registration number with 4–15 letters or digits.');
    return plate;
  };

  const reserve = async (slotId) => {
    setError(''); setBusy(true);
    try {
      const plate = validateDetails();
      const availableSlots = slots.filter((slot) => slot.status === 'available');
      const candidates = slotId
        ? availableSlots.filter((slot) => slot.id === slotId)
        : availableSlots.map((slot) => ({ slot, route: buildIndoorRoute(slot) }))
          .filter((candidate) => candidate.route)
          .sort((a, b) => a.route.distance_units - b.route.distance_units)
          .map((candidate) => candidate.slot);
      const selected = candidates[0];
      if (!selected) throw new Error(slotId ? 'That slot is no longer available. Choose another available slot.' : 'Sorry, no parking slots are currently available.');
      const entry = await demoFetch('/entries', { method: 'POST', body: JSON.stringify({ registration_number: plate, vehicle_type: vehicleType, confidence: 1, manual_confirmation: true, camera_event_id: crypto.randomUUID() }) });
      const session = await demoFetch(`/entries/${entry.session_id}/allocate`, { method: 'POST', body: JSON.stringify({ request_id: crypto.randomUUID(), candidates: candidates.map((slot) => ({ slot_id: slot.id, distance_units: buildIndoorRoute(slot)?.distance_units ?? 0 })) }) });
      finishAllocation(session, selected, slotId ? 'manual' : 'auto');
    } catch (e) {
      setError(e.message || 'The slot could not be reserved.');
    } finally { setBusy(false); }
  };

  const openManual = () => {
    setManualOpen(true);
    setManualDetailsOpen(false);
    setManualZone((current) => slots.some((slot) => slot.zone === current) ? current : (slots[0]?.zone || 'A'));
    setError('');
  };

  const availableCount = slots.filter((slot) => slot.status === 'available').length;
  const selectedStillAvailable = slots.some((slot) => slot.id === selectedSlot && slot.status === 'available');
  const manualZones = [...new Set(slots.map((slot) => slot.zone))];
  const requestedMode = searchParams.get('mode');

  return (
    <>
      <PageHeader title="Choose your parking" subtitle="Scan the entrance QR code to open this page, enter your vehicle details, then choose how to park." />
      {entryToken && <p className="card mb-4 p-4 text-sm text-cyan-200" role="status">Verifying Demo entry QR and assigning the nearest available bay…</p>}
      {!manualOpen && <section className="card mb-5 p-5 sm:p-6">
        <h2 className="mb-1 font-semibold">Vehicle details</h2>
          <p className="mb-4 text-xs text-slate-400">Demo mode is on. Your parking selection stays in this browser and does not change Firebase.</p>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="label" htmlFor="vehicle-number">Vehicle registration number</label>
            <input id="vehicle-number" className="input uppercase" autoComplete="off" value={registration} onChange={(e) => setRegistration(e.target.value.toUpperCase())} placeholder="e.g. TN 58 AB 1234" />
          </div>
          <div>
            <label className="label" htmlFor="vehicle-type">Vehicle type</label>
            <select id="vehicle-type" className="input" value={vehicleType} onChange={(e) => setVehicleType(e.target.value)}>
              {['car', 'motorcycle', 'van', 'truck', 'bus', 'other'].map((kind) => <option key={kind} value={kind}>{kind[0].toUpperCase() + kind.slice(1)}</option>)}
            </select>
          </div>
        </div>
      </section>}

      <div className="grid gap-4 sm:grid-cols-2">
        <button type="button" disabled={busy || manualOpen} onClick={() => reserve(null)} className={`group card flex min-h-40 flex-col items-start justify-between p-5 text-left transition hover:border-cyan-300/60 hover:bg-cyan-400/[0.04] disabled:opacity-50 sm:p-6 ${requestedMode === 'auto' ? 'border-cyan-300/50' : ''}`}>
          <span className="grid h-11 w-11 place-items-center rounded-xl bg-cyan-400 text-navy-900"><Car /></span>
          <span className="mt-4 block w-full">
            <span className="flex items-center justify-between text-lg font-bold">Auto Park <ArrowRight size={18} className="text-cyan-300 transition-transform group-hover:translate-x-1" /></span>
            <span className="mt-1 block text-xs text-slate-400">Reserve the nearest available slot automatically.</span>
          </span>
        </button>
        <button type="button" disabled={busy || manualOpen} onClick={openManual} className="group card flex min-h-40 flex-col items-start justify-between p-5 text-left transition hover:border-cyan-300/60 hover:bg-cyan-400/[0.04] disabled:opacity-50 sm:p-6">
          <span className="grid h-11 w-11 place-items-center rounded-xl bg-cyan-400/15 text-cyan-300"><CircleParking /></span>
          <span className="mt-4 block w-full">
            <span className="flex items-center justify-between text-lg font-bold">Manual Park <ArrowRight size={18} className="text-cyan-300 transition-transform group-hover:translate-x-1" /></span>
            <span className="mt-1 block text-xs text-slate-400">Choose an available bay from the current layout.</span>
          </span>
        </button>
      </div>

      {manualOpen && <section className="card mt-5 p-4 sm:p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div><h2 className="font-semibold">Select an available slot</h2><p className="text-xs text-slate-400">Demo availability updates as the simulator runs. Occupied and reserved slots cannot be selected.</p></div>
        </div>
        <div className="mb-3 flex flex-wrap gap-2 text-xs">
          <span className="rounded-full bg-emerald-400/10 px-2.5 py-1 text-emerald-200">{availableCount} available</span>
          <span className="rounded-full bg-red-400/10 px-2.5 py-1 text-red-200">{slots.filter((s) => s.status === 'occupied').length} occupied</span>
          <span className="rounded-full bg-amber-400/10 px-2.5 py-1 text-amber-100">{slots.filter((s) => s.status === 'reserved').length} reserved</span>
        </div>
        {!slots.length ? <p className="py-8 text-center text-sm text-slate-400">No demo slots are configured for facility {facilityId}.</p>
            : availableCount === 0 ? <p className="rounded-xl border border-amber-400/20 bg-amber-400/5 p-4 text-center text-sm text-amber-100">Sorry, no parking slots are currently available.</p>
              : <>
                <div className="mb-3 flex flex-wrap gap-2">
                  {manualZones.map((zoneId) => {
                    const zone = ZONES.find((item) => item.id === zoneId) || { name: `Zone ${zoneId}` };
                    return <button key={zoneId} type="button" onClick={() => { setManualZone(zoneId); setSelectedSlot(''); setManualDetailsOpen(false); }} className={`rounded-xl px-3 py-2 text-xs font-medium ${manualZone === zoneId ? 'bg-cyan-400 text-navy-900' : 'bg-white/5 text-slate-300 hover:bg-white/10'}`}>{zone.name}</button>;
                  })}
                </div>
                <CctvPanel camId={`CAM-${manualZone}`} title={ZONES.find((item) => item.id === manualZone)?.label || `Zone ${manualZone}`}>
                  <SlotGrid slots={slots.filter((slot) => slot.zone === manualZone)} selectedId={selectedSlot} onSelect={setSelectedSlot} />
                </CctvPanel>
                {selectedSlot && <p className="mt-3 text-xs text-cyan-200">Selected {selectedSlot} · {floorName(slots.find((slot) => slot.id === selectedSlot) || {})}</p>}
              </>}
        {selectedSlot && !selectedStillAvailable && <p className="mt-3 text-xs text-amber-200">That slot is no longer available. Choose another available bay.</p>}
        {selectedSlot && !manualDetailsOpen && <button type="button" disabled={!selectedStillAvailable} onClick={() => setManualDetailsOpen(true)} className="btn-primary mt-4 min-h-11 w-full">
          <Car size={17} /> Park Here
        </button>}
        {manualDetailsOpen && <div className="mt-5 border-t border-white/10 pt-5">
          <h3 className="mb-1 font-semibold">Vehicle details</h3>
          <p className="mb-4 text-xs text-slate-400">Enter these once to reserve {selectedSlot} and get your route.</p>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label" htmlFor="manual-vehicle-number">Vehicle registration number</label>
              <input id="manual-vehicle-number" className="input uppercase" autoComplete="off" value={registration} onChange={(e) => setRegistration(e.target.value.toUpperCase())} placeholder="e.g. TN 58 AB 1234" />
            </div>
            <div>
              <label className="label" htmlFor="manual-vehicle-type">Vehicle type</label>
              <select id="manual-vehicle-type" className="input" value={vehicleType} onChange={(e) => setVehicleType(e.target.value)}>
                {['car', 'motorcycle', 'van', 'truck', 'bus', 'other'].map((kind) => <option key={kind} value={kind}>{kind[0].toUpperCase() + kind.slice(1)}</option>)}
              </select>
            </div>
          </div>
          <div className="mt-4 flex flex-col-reverse gap-2 sm:flex-row">
            <button type="button" className="btn-ghost justify-center" onClick={() => setManualDetailsOpen(false)}>Back to slot selection</button>
            <button type="button" disabled={busy || !selectedStillAvailable} onClick={() => reserve(selectedSlot)} className="btn-primary min-h-11 flex-1 justify-center disabled:opacity-50">
              <CheckCircle2 size={17} /> {busy ? 'Reserving selected slot…' : `Confirm and reserve ${selectedSlot}`}
            </button>
          </div>
        </div>}
      </section>}

      {error && <div className="mt-4 flex items-start gap-2 rounded-xl border border-red-400/25 bg-red-400/5 p-3 text-sm text-red-200" role="alert"><AlertCircle className="mt-0.5 shrink-0" size={17} />{error}</div>}
      <p className="mt-4 text-center text-xs text-slate-500">Facility {facilityId} · Demo parking data is saved to this browser.</p>
    </>
  );
}
