/* Staff console: review queue, manual allocation, and clearly labelled camera/sensor testing. */
import { useCallback, useEffect, useState } from 'react';
import { QRCodeSVG } from 'qrcode.react';
import { publicFetchWithHeaders, publicFetch } from '../api';
import { FACILITY, useSite } from '../site';
import { operatorFetch, useKey } from '../staff';
import PageHeader from '../components/PageHeader';

const id = () => `TEST-${Date.now()}-${Math.floor(Math.random() * 1e6)}`;

export default function Operator() {
  const site = useSite();
  const [opKey, setOpKey] = useKey('spacesync-operator');
  const [devKey, setDevKey] = useKey('spacesync-detector');
  const [visits, setVisits] = useState([]);
  const [plate, setPlate] = useState('');
  const [confidence, setConfidence] = useState(0.95);
  const [slot, setSlot] = useState('');
  const [link, setLink] = useState('');
  const [message, setMessage] = useState('');

  const load = useCallback(() => {
    if (opKey.length >= 32) operatorFetch(opKey, `/facilities/${FACILITY}/visits`)
      .then((v) => setVisits(v.filter((x) => ['needs_review', 'waiting_for_slot', 'allocated'].includes(x.status))))
      .catch((e) => setMessage(e.message));
  }, [opKey]);
  useEffect(() => { load(); const t = setInterval(load, 5000); return () => clearInterval(t); }, [load]);

  if (site.mode !== 'firebase') {
    return <PageHeader title="Staff console" subtitle={site.error || 'Available when the backend runs with PARKING_MODE=firebase.'} />;
  }

  const run = async (action) => {
    setMessage('');
    try {
      const result = await action();
      if (result?.qr_token) setLink(`${window.location.origin}/find#t=${result.qr_token}`);
      setMessage(result?.conflict ? `Refused: ${result.conflict.replaceAll('_', ' ')}` : result?.matched === false ? 'No session matched; needs review.' : 'Done.');
    } catch (e) { setMessage(e.message); }
    load();
  };
  const send = (path, body) => publicFetchWithHeaders(`/api/v1/detection/${path}`, { 'X-Detector-Key': devKey }, { method: 'POST', body });
  const target = slot || site.slots[0]?.id;
  const where = { facility_id: FACILITY, slot_id: target };
  const times3 = async (path, body) => { let r; for (let i = 0; i < 3; i += 1) r = await send(path, body); return r; };
  const readImage = (file) => run(async () => {
    const form = new FormData(); form.append('file', file);
    const response = await fetch(`${import.meta.env.VITE_API_BASE_URL || ''}/api/v1/vehicles/detect-number-plate`, { method: 'POST', body: form });
    const data = await response.json();
    if (!data.success) throw new Error(data.message || data.detail || 'Plate not read.');
    setPlate(data.vehicle_number); setConfidence(data.confidence);
  });

  return (
    <>
      <PageHeader title="Staff console" subtitle={`Facility ${FACILITY}`} />
      <p role="status" className="mb-4 min-h-5 text-sm text-cyan-200">{message}</p>
      <div className="grid gap-10 lg:grid-cols-2">
        <section>
          <h2 className="section">Cars that have not parked yet</h2>
          <label className="label">Staff key<input type="password" className="input mt-1" value={opKey} onChange={(e) => setOpKey(e.target.value)} /></label>
          <ul className="mt-4 divide-y divide-white/5 text-sm">
            {!visits.length && <li className="text-slate-400">The queue is empty.</li>}
            {visits.map((v) => (
              <li key={v.visit_id} className="flex flex-wrap items-center justify-between gap-2 py-3">
                <span>{v.registration_number} <span className="text-slate-400">{v.assigned_slot_id || v.status.replaceAll('_', ' ')}</span></span>
                <span className="flex gap-2">
                  {v.status === 'needs_review'
                    ? <button className="btn-primary" onClick={() => run(() => operatorFetch(opKey, `/visits/${v.visit_id}/confirm`, { registration_number: window.document.getElementById(`p-${v.visit_id}`).value }))}>Confirm plate</button>
                    : <>
                      <button className="btn-ghost" onClick={() => run(() => operatorFetch(opKey, `/visits/${v.visit_id}/qr`, {}))}>Show QR</button>
                      <button className="btn-ghost" onClick={() => run(() => operatorFetch(opKey, `/visits/${v.visit_id}/allocate`, { slot_id: slot || null }))}>{slot ? `Move to ${slot}` : 'Reassign'}</button>
                    </>}
                  <button className="btn-ghost" onClick={() => run(() => operatorFetch(opKey, `/visits/${v.visit_id}/cancel`, {}))}>Cancel</button>
                </span>
                {v.status === 'needs_review' && <input id={`p-${v.visit_id}`} aria-label="Correct plate" className="input" defaultValue={v.registration_number} />}
              </li>
            ))}
          </ul>
          {link && <div className="mt-6"><div className="inline-block rounded-lg bg-white p-3"><QRCodeSVG value={link} size={180} /></div><p className="mt-2 break-all text-xs text-slate-400"><a className="underline" href={link}>{link}</a></p></div>}
        </section>

        <section>
          <h2 className="section">Camera and sensor testing</h2>
          <p className="notice">Test events are not camera detections, but they change the slot records of this facility.</p>
          <label className="label">Device key<input type="password" className="input mt-1" value={devKey} onChange={(e) => setDevKey(e.target.value)} /></label>
          <label className="label mt-3">Read a plate from a photo<input type="file" accept="image/*" className="input mt-1" onChange={(e) => e.target.files[0] && readImage(e.target.files[0])} /></label>
          <div className="mt-3 grid grid-cols-2 gap-3">
            <label className="label">Plate<input className="input mt-1 uppercase" value={plate} onChange={(e) => setPlate(e.target.value)} /></label>
            <label className="label">Slot<select className="input mt-1" value={target || ''} onChange={(e) => setSlot(e.target.value)}>{site.slots.map((s) => <option key={s.id}>{s.id}</option>)}</select></label>
          </div>
          <label className="label mt-3">Recognition confidence: {Number(confidence).toFixed(2)}<input type="range" min="0" max="1" step="0.01" className="w-full" value={confidence} onChange={(e) => setConfidence(Number(e.target.value))} /></label>
          <div className="mt-4 flex flex-wrap gap-2">
            <button className="btn-primary" onClick={() => run(() => send('entry', { ...{ event_id: id(), camera_id: 'CAM-ENTRY', is_test: true }, facility_id: FACILITY, registration_number: plate, confidence: Number(confidence) }))}>Car arrives</button>
            <button className="btn-ghost" onClick={() => run(() => times3('observations', { ...where, occupied: true, registration_number: plate, confidence: Number(confidence) }))}>Camera sees plate in slot</button>
            <button className="btn-ghost" onClick={() => run(() => times3('sensors', { ...where, occupied: true }))}>Sensor: occupied</button>
            <button className="btn-ghost" onClick={() => run(() => times3('sensors', { ...where, occupied: false }))}>Sensor: empty</button>
            <button className="btn-ghost" onClick={() => run(() => send('exit', { event_id: id(), facility_id: FACILITY, registration_number: plate, confidence: Number(confidence) }))}>Car at exit</button>
            <button className="btn-ghost" onClick={() => run(async () => { await publicFetch('/api/v1/health'); for (const s of site.slots) await times3('sensors', { facility_id: FACILITY, slot_id: s.id, occupied: false }); })}>All sensors empty</button>
          </div>
        </section>
      </div>
    </>
  );
}
