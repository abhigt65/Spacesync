/* One view of the parking site for every page.
   Live mode reads the backend (never mock data); demo mode reads the in-browser simulator. */
import { useEffect, useState } from 'react';
import { onValue, ref } from 'firebase/database';
import { publicFetch } from './api';
import { firebaseDatabase } from './firebase';
import { useParking } from './context/ParkingContext';

export const FACILITY = import.meta.env.VITE_FACILITY_ID || 'MALL-01';

export const BAY = {
  available: { label: 'Available', color: '#34d399' },
  occupied: { label: 'Occupied', color: '#f87171' },
  reserved: { label: 'Reserved', color: '#facc15' },
  unknown: { label: 'Unknown', color: '#64748b' },
  attention: { label: 'Needs verification', color: '#fb923c' },
};

const fromApi = (s) => ({
  id: s.slot_id, zone: s.zone, floor: s.floor, row: s.row, column: s.column,
  status: s.needs_verification ? 'attention' : s.status.toLowerCase(),
  full: s.status === 'Occupied',
});

export function useSite() {
  const demo = useParking();
  const [live, setLive] = useState(null);
  const [error, setError] = useState('');
  const isLive = demo.mode === 'firebase';

  useEffect(() => {
    if (!isLive) return undefined;
    let active = true;
    const load = () => publicFetch(`/api/v1/facilities/${FACILITY}/status`)
      .then((data) => { if (active) { setLive(data); setError(''); } })
      .catch((e) => { if (active) { setLive(null); setError(e.message); } });
    load();
    const timer = setInterval(load, 4000);
    // Firebase push, when the web config is present, refreshes immediately.
    const off = firebaseDatabase ? onValue(ref(firebaseDatabase, 'public_slots'), load, () => {}) : null;
    return () => { active = false; clearInterval(timer); off?.(); };
  }, [isLive]);

  if (demo.mode === 'demo') {
    return {
      mode: 'demo', error: '', cameras: [], sensors: 0,
      slots: demo.slots.map((s) => ({ ...s, column: s.column ?? s.col, vehicle: s.vehicle?.number })),
      active: demo.slots.filter((s) => s.status === 'occupied').length,
      activity: demo.activity.map((a) => ({ kind: a.type, text: a.text, at: new Date(a.time).getTime() })),
    };
  }
  return {
    mode: demo.mode,
    error: demo.mode === 'offline' ? 'Cannot reach the SpaceSync backend. Start it on port 8000.' : error,
    slots: (live?.slots || []).map(fromApi),
    cameras: live?.cameras || [], sensors: live?.sensors_connected || 0,
    active: live?.active_vehicles ?? null, activity: live?.activity || [],
  };
}
