import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { FACILITY, useSite } from '../site';
import { operatorFetch, useKey } from '../staff';
import { formatPlate } from '../utils';
import PageHeader from '../components/PageHeader';

export default function Vehicles() {
  const site = useSite();
  const [key, setKey] = useKey('spacesync-operator');
  const [visits, setVisits] = useState([]);
  const [error, setError] = useState('');
  const live = site.mode === 'firebase';

  const load = useCallback(() => {
    if (!live || key.length < 32) return;
    operatorFetch(key, `/facilities/${FACILITY}/visits`)
      .then((v) => { setVisits(v); setError(''); }).catch((e) => { setVisits([]); setError(e.message); });
  }, [live, key]);
  useEffect(() => { load(); const t = setInterval(load, 5000); return () => clearInterval(t); }, [load]);

  const rows = site.mode === 'demo'
    ? site.slots.filter((s) => s.vehicle).map((s) => ({ visit_id: s.id, registration_number: s.vehicle, location_slot_id: s.id, status: 'parked' }))
    : visits;

  return (
    <>
      <PageHeader title="Vehicles" subtitle={site.mode === 'demo' ? 'Simulated vehicles.' : 'Staff only: number plates are private.'}
        action={site.mode === 'demo' && (
          <div className="flex gap-2"><Link to="/allocate" className="btn-primary">Auto or manual park</Link><Link to="/park" className="btn-ghost">Scan plate</Link><Link to="/booking" className="btn-ghost">Bookings</Link></div>
        )} />
      {site.error && <p role="alert" className="notice">{site.error}</p>}
      {live && <label className="mb-5 block max-w-sm"><span className="label">Staff key</span><input type="password" autoComplete="off" className="input" value={key} onChange={(e) => setKey(e.target.value)} /></label>}
      {error && <p role="alert" className="notice">{error}</p>}
      {!rows.length ? <p className="text-sm text-slate-400">No vehicles to show.</p> : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[560px] text-left text-sm">
            <thead className="text-slate-400"><tr>{['Registration', 'Status', 'Assigned', 'Location', 'Entered'].map((h) => <th key={h} className="py-2 pr-4 font-medium">{h}</th>)}</tr></thead>
            <tbody className="divide-y divide-white/5">
              {rows.map((v) => (
                <tr key={v.visit_id}>
                  <td className="py-2.5 pr-4 font-semibold">{formatPlate(v.registration_number)}{v.is_test && <span className="ml-2 text-xs font-normal text-orange-300">test</span>}</td>
                  <td className="pr-4">{v.status.replaceAll('_', ' ')}</td>
                  <td className="pr-4">{v.assigned_slot_id || '—'}</td>
                  <td className="pr-4">{v.location_slot_id ? <Link className="text-cyan-300 underline" to={`/live?slot=${v.location_slot_id}`}>{v.location_slot_id}</Link> : '—'}</td>
                  <td>{v.entry_time ? new Date(v.entry_time).toLocaleString() : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
