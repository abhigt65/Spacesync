export default function Devices({ site }) {
  if (site.mode === 'demo') return <p className="text-sm text-slate-400">Demo simulation. No camera or sensor is connected.</p>;
  return (
    <ul className="space-y-2 text-sm">
      {!site.cameras.length && <li className="text-slate-400">No cameras registered.</li>}
      {site.cameras.map((c) => (
        <li key={c.camera_id} className="flex justify-between gap-3">
          <span>{c.name || c.camera_id}</span>
          <span className={c.connected ? 'text-emerald-300' : 'text-slate-500'}>{c.connected ? 'Connected' : 'Disconnected'}</span>
        </li>
      ))}
      <li className="flex justify-between"><span>Occupancy sensors reporting</span><span>{site.sensors} of {site.slots.length}</span></li>
    </ul>
  );
}
