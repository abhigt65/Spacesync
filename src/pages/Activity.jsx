import { useState } from 'react';
import { useSite } from '../site';
import PageHeader from '../components/PageHeader';
import Events from '../components/Events';

export default function Activity() {
  const site = useSite();
  const [kind, setKind] = useState('all');
  const kinds = [...new Set(site.activity.map((a) => a.kind))];
  return (
    <>
      <PageHeader title="Parking history" subtitle={site.mode === 'demo' ? 'Simulated events.' : 'The latest 100 events. Number plates are only shown to staff.'}
        action={kinds.length > 1 && (
          <select className="input w-auto" aria-label="Filter by event" value={kind} onChange={(e) => setKind(e.target.value)}>
            <option value="all">All events</option>
            {kinds.map((k) => <option key={k} value={k}>{k.replace('_', ' ')}</option>)}
          </select>
        )} />
      {site.error && <p role="alert" className="notice">{site.error}</p>}
      <div className="max-w-3xl"><Events items={site.activity.filter((a) => kind === 'all' || a.kind === kind)} /></div>
    </>
  );
}
