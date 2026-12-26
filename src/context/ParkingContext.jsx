import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { generateSlots, seedActivity } from '../data/mockData';
import { formatPlate, normalizePlate } from '../utils';
import { demoFetch, publicFetch } from '../api';

const Ctx = createContext(null);
export const useParking = () => useContext(Ctx);

const KEY = 'parkvision-state-v1';
const load = () => {
  try { return JSON.parse(localStorage.getItem(KEY)); } catch { return null; }
};
const randLetter = () => String.fromCharCode(65 + Math.floor(Math.random() * 26));

export function ParkingProvider({ children }) {
  const saved = useMemo(load, []);
  const restoreDemo = saved?.demoMode === true && Array.isArray(saved?.slots) && saved.slots.length > 0;
  const [slots, setSlots] = useState(restoreDemo ? saved.slots : generateSlots());
  const [activity, setActivity] = useState(restoreDemo && Array.isArray(saved.activity) ? saved.activity : seedActivity());
  const [myVehicle, setMyVehicle] = useState(restoreDemo ? saved.myVehicle : null);
  const [bookings, setBookings] = useState(restoreDemo && Array.isArray(saved.bookings) ? saved.bookings : []);
  const [activeAllocation, setActiveAllocation] = useState(restoreDemo ? saved.activeAllocation : null);
  const [selectedId, setSelectedId] = useState(null);
  // Which backend is running: 'demo', 'firebase', 'offline' (never silently demo) or null while asking.
  const [mode, setMode] = useState(null);
  useEffect(() => {
    let timer;
    const ask = () => publicFetch('/api/v1/system').then((r) => setMode(r.mode))
      .catch(() => { setMode('offline'); timer = setTimeout(ask, 5000); });
    ask();
    return () => clearTimeout(timer);
  }, []);
  const [simulationRunning, setSimulationRunning] = useState(restoreDemo ? saved.simulationRunning : true);

  // Save to the browser so the demo survives a page refresh
  useEffect(() => {
    try { localStorage.setItem(KEY, JSON.stringify({ demoMode: true, slots, activity, myVehicle, bookings, activeAllocation, simulationRunning })); } catch {}
  }, [slots, activity, myVehicle, bookings, activeAllocation, simulationRunning]);

  const log = useCallback((type, text) => {
    setActivity((a) => [{ id: Date.now() + Math.random(), type, text, time: new Date().toISOString() }, ...a].slice(0, 50));
  }, []);

  const patchSlot = useCallback((id, patch) => {
    setSlots((all) => all.map((s) => (s.id === id ? { ...s, ...patch } : s)));
  }, []);

  // Simulated live sensors: every few seconds another vehicle arrives or leaves
  const live = useRef({});
  live.current = { slots, selectedId, myVehicle };
  useEffect(() => {
    if (!simulationRunning || mode !== 'demo') return undefined;
    const timer = setInterval(() => {
      const { slots, selectedId, myVehicle } = live.current;
      const pool = slots.filter(
        (s) => ['available', 'occupied'].includes(s.status) && s.id !== selectedId && s.id !== myVehicle?.slotId
      );
      if (!pool.length) return;
      const s = pool[Math.floor(Math.random() * pool.length)];
      if (s.status === 'available') {
        const number = `TN58${randLetter()}${randLetter()}${1000 + Math.floor(Math.random() * 8999)}`;
        patchSlot(s.id, { status: 'occupied', vehicle: { number, type: 'Car' } });
        log('parked', `${formatPlate(number)} parked at ${s.id}`);
      } else {
        patchSlot(s.id, { status: 'available', vehicle: null });
        log('left', `${formatPlate(s.vehicle?.number)} left ${s.id}`);
      }
    }, 9000);
    return () => clearInterval(timer);
  }, [log, patchSlot, simulationRunning, mode]);

  const stats = useMemo(() => {
    const count = (k) => slots.filter((s) => s.status === k).length;
    return { total: slots.length, available: count('available'), occupied: count('occupied'), reserved: count('reserved'), unknown: count('unknown') };
  }, [slots]);

  const parkVehicle = ({ number, type }) => {
    const slot = slots.find((s) => s.id === selectedId);
    if (!slot || slot.status !== 'available') return false;
    const plate = normalizePlate(number);
    patchSlot(slot.id, { status: 'occupied', vehicle: { number: plate, type } });
    setMyVehicle({ number: plate, type, slotId: slot.id, since: new Date().toISOString() });
    setSelectedId(null);
    log('parked', `${formatPlate(plate)} parked at ${slot.id}`);
    return true;
  };

  const leaveSlot = () => {
    if (!myVehicle) return;
    patchSlot(myVehicle.slotId, { status: 'available', vehicle: null });
    log('left', `${formatPlate(myVehicle.number)} left ${myVehicle.slotId}`);
    setMyVehicle(null);
  };

  const reserveSlot = (details) => {
    const slot = slots.find((s) => s.id === details.slotId);
    if (!slot || slot.status !== 'available') return null;
    const now = Date.now();
    const id = `PV-${Math.floor(100000 + Math.random() * 900000)}`;
    const booking = {
      id, booking_id: id, slotId: slot.id, slot_id: slot.id,
      zone: slot.zone, floor: slot.floor || null,
      registration_number: normalizePlate(details.registration_number || details.number || ''),
      vehicle_type: details.vehicle_type || details.type || 'car',
      duration_minutes: Number(details.duration_minutes || 60),
      createdAt: new Date(now).toISOString(), created_at: now,
      expires_at: now + Number(details.duration_minutes || 60) * 60_000,
      status: 'active',
    };
    patchSlot(slot.id, { status: 'reserved' });
    setBookings((b) => [booking, ...b]);
    setSelectedId(null);
    log('reserved', `Slot ${slot.id} reserved for ${details.duration_minutes || 60} minutes`);
    return booking;
  };

  const cancelBooking = (id) => {
    const b = bookings.find((x) => x.id === id || x.booking_id === id);
    if (!b) return;
    const slotId = b.slotId || b.slot_id;
    patchSlot(slotId, { status: 'available' });
    setBookings((all) => all.map((x) => (x.id === b.id ? { ...x, status: 'cancelled' } : x)));
    log('cancelled', `Reservation for ${slotId} cancelled`);
  };

  const applyAllocation = useCallback((allocation) => {
    const slot = slots.find((item) => item.id === allocation.slot_id);
    if (!slot || slot.status !== 'available') throw new Error('That slot is no longer available. Choose another available slot.');
    const localAllocation = {
      ...allocation,
      status: 'active',
      row: allocation.row ?? slot.row,
      column: allocation.column ?? slot.column ?? slot.col,
      floor: allocation.floor || slot.floor || null,
    };
    setActiveAllocation(localAllocation);
    setSlots((all) => all.map((slot) => slot.id === allocation.slot_id
      ? { ...slot, status: 'reserved', floor: localAllocation.floor }
      : slot));
    setSelectedId(allocation.slot_id);
    log('reserved', `Slot ${allocation.slot_id} reserved for ${formatPlate(allocation.registration_number)}`);
    setBookings((all) => [{
      ...localAllocation, id: localAllocation.booking_id, slotId: localAllocation.slot_id,
      slot_id: localAllocation.slot_id, createdAt: new Date(localAllocation.created_at).toISOString(),
    }, ...all]);
  }, [log, slots]);

  const completeAllocation = useCallback(async (allocation) => {
    const slot = slots.find((item) => item.id === allocation?.slot_id);
    if (!allocation?.slot_id || !slot || slot.status !== 'reserved') {
      throw new Error('This demo reservation is no longer available. Please choose another slot.');
    }
    let session = { session_id: allocation.session_id || `DEMO-PS-${Date.now()}`, status: 'in_use' };
    if (allocation.session_id?.startsWith('DSE-')) {
      for (let i = 0; i < 3; i += 1) {
        const response = await demoFetch('/sensors', { method: 'POST', body: JSON.stringify({ event_id: crypto.randomUUID(), session_id: allocation.session_id, slot_id: allocation.slot_id, sensor_id: `SIM-${allocation.slot_id}`, occupied: true }) });
        session = response.session;
      }
      if (session.status !== 'in_use' || !session.parking_started_at) throw new Error('Stable simulated sensor readings did not confirm the assigned bay.');
    }
    setActiveAllocation((current) => current?.booking_id === allocation.booking_id
      ? { ...current, ...session, status: 'in_use', session_id: session.session_id }
      : current);
    setSlots((all) => all.map((slot) => slot.id === allocation.slot_id
      ? { ...slot, status: 'occupied', vehicle: { number: allocation.registration_number, type: allocation.vehicle_type } }
      : slot));
    setMyVehicle({ number: allocation.registration_number, type: allocation.vehicle_type, slotId: allocation.slot_id, since: new Date().toISOString() });
    setBookings((all) => all.map((booking) => booking.booking_id === allocation.booking_id ? { ...booking, status: 'in_use' } : booking));
    setSelectedId(allocation.slot_id);
    log('parked', `${formatPlate(allocation.registration_number)} parked at ${allocation.slot_id}`);
    return session;
  }, [log, slots]);

  const clearAllocation = useCallback((bookingId) => {
    const current = activeAllocation;
    if (bookingId && current?.booking_id !== bookingId) return;
    if (current) {
      setSlots((all) => all.map((slot) => slot.id === current.slot_id && slot.status === 'reserved'
        ? { ...slot, status: 'available' } : slot));
      setBookings((all) => all.map((booking) => booking.booking_id === current.booking_id
        ? { ...booking, status: 'cancelled' } : booking));
      log('cancelled', `Reservation for ${current.slot_id} cancelled`);
    }
    setActiveAllocation(null);
  }, [activeAllocation, log]);

  const leaveAllocation = useCallback(async (allocation) => {
    if (!allocation) return;
    if (allocation.session_id?.startsWith('DSE-') && allocation.status === 'in_use') {
      const exit = await demoFetch('/exit-camera', { method: 'POST', body: JSON.stringify({ event_id: crypto.randomUUID(), registration_number: allocation.registration_number, confidence: 1 }) });
      if (!exit.verified) throw new Error(exit.reason || 'Exit camera verification needs manual review.');
      let result;
      for (let i = 0; i < 3; i += 1) {
        result = await demoFetch('/sensors', { method: 'POST', body: JSON.stringify({ event_id: crypto.randomUUID(), session_id: allocation.session_id, slot_id: allocation.slot_id, sensor_id: `SIM-${allocation.slot_id}`, occupied: false }) });
      }
      if (!result?.completed) throw new Error('Exit camera verified, but stable simulated empty-slot readings are still required. Session remains open.');
    }
    setSlots((all) => all.map((slot) => slot.id === allocation.slot_id
      ? { ...slot, status: 'available', vehicle: null } : slot));
    setMyVehicle((current) => current?.slotId === allocation.slot_id ? null : current);
    setBookings((all) => all.map((booking) => booking.booking_id === allocation.booking_id
      ? { ...booking, status: 'completed' } : booking));
    setActiveAllocation((current) => current?.booking_id === allocation.booking_id ? null : current);
    log('left', `${formatPlate(allocation.registration_number)} left ${allocation.slot_id}`);
  }, [log]);

  const resetDemo = () => {
    setSlots(generateSlots()); setActivity(seedActivity());
    setMyVehicle(null); setBookings([]); setActiveAllocation(null); setSelectedId(null);
  };

  const value = { slots, stats, activity, myVehicle, bookings, activeAllocation, selectedId, mode, simulationRunning, setSimulationRunning, setSelectedId, parkVehicle, leaveSlot, reserveSlot, cancelBooking, applyAllocation, completeAllocation, clearAllocation, leaveAllocation, resetDemo };
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
