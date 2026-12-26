/* Live "Find my vehicle": opened from the QR code. The token stays in the URL fragment. */
import { useEffect, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { publicFetchWithHeaders } from '../api';
import { useSite } from '../site';
import { formatPlate } from '../utils';
import PageHeader from '../components/PageHeader';
import IsoGarage from '../components/IsoGarage';

const KEY = 'spacesync-visit';
const STATUS = { needs_review: 'Waiting for staff to check the number plate', waiting_for_slot: 'Waiting for a free slot',
  allocated: 'Drive to your slot', parked: 'Parked', exiting: 'Leaving', completed: 'Completed', cancelled: 'Cancelled' };
const duration = (ms) => `${Math.floor(ms / 3600000)} h ${Math.floor(ms / 60000) % 60} min`;

export default function FindSession() {
  const site = useSite();
  const { hash } = useLocation();
  const navigate = useNavigate();
  const [token, setToken] = useState(() => localStorage.getItem(KEY));
  const [visit, setVisit] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    const fresh = new URLSearchParams(hash.slice(1)).get('t');
    if (!fresh) return;
    localStorage.setItem(KEY, fresh); setToken(fresh); setVisit(null);
    navigate('/find', { replace: true });
  }, [hash, navigate]);

  useEffect(() => {
    if (!token) return undefined;
    let active = true;
    const load = () => publicFetchWithHeaders('/api/v1/visit', { 'X-Visit-Token': token })
      .then((v) => { if (active) { setVisit(v); setError(''); } })
      .catch((e) => {
        if (!active) return;
        if (e.status === 404) { localStorage.removeItem(KEY); setVisit(null); }
        setError(e.message);
      });
    load();
    const timer = setInterval(load, 4000);
    return () => { active = false; clearInterval(timer); };
  }, [token]);

  if (!visit) {
    return (
      <>
        <PageHeader title="Find my vehicle" subtitle="Scan the QR code from the entrance with your phone camera to open your parking session." />
        {error && <p role="alert" className="notice">{error}</p>}
      </>
    );
  }
  const slotId = visit.location_slot_id;
  const rows = [['Status', STATUS[visit.status]], ['Zone', visit.zone || '—'], ['Floor', visit.floor || '—'],
    ['Entered', new Date(visit.entry_time).toLocaleString()],
    ['Duration', duration((visit.exit_time || Date.now()) - visit.entry_time)]];

  return (
    <>
      <PageHeader title="Find my vehicle" subtitle={formatPlate(visit.registration_number)} />
      {error && <p role="alert" className="notice">{error}</p>}
      <div className="grid gap-6 xl:grid-cols-[18rem_1fr]">
        <div>
          <p className="text-sm text-slate-400">{visit.actual_slot_id ? 'Your vehicle is in' : 'Your assigned slot'}</p>
          <p className="figure !text-6xl text-cyan-300">{slotId || '—'}</p>
          {visit.mismatch && <p className="mt-2 text-sm text-orange-300">You were assigned {visit.assigned_slot_id}. The route now leads to where the car was seen.</p>}
          {visit.association === 'inferred' && <p className="mt-2 text-sm text-orange-300">The number plate was not read in this slot, so this location is not yet confirmed.</p>}
          <dl className="mt-5 divide-y divide-white/5 text-sm">
            {rows.map(([k, v]) => <div key={k} className="flex justify-between gap-4 py-2"><dt className="text-slate-400">{k}</dt><dd className="text-right">{v}</dd></div>)}
          </dl>
        </div>
        <div className="stage"><IsoGarage slots={site.slots} targetId={slotId} /></div>
      </div>
    </>
  );
}
