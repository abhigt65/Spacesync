import { useState } from 'react';
import { useParking } from '../context/ParkingContext';
import PageHeader from '../components/PageHeader';
import ActivityList from '../components/ActivityList';

const FILTERS = {
  all: { label: 'All', types: null },
  parking: { label: 'Parking', types: ['parked', 'left'] },
  reservations: { label: 'Reservations', types: ['reserved', 'cancelled'] },
};

export default function Activity() {
  const { activity } = useParking();
  const [filter, setFilter] = useState('all');
  const { types } = FILTERS[filter];
  const items = types ? activity.filter((a) => types.includes(a.type)) : activity;

  return (
    <>
      <PageHeader title="Activity" subtitle="Recent parking and reservation events" />
      <div className="mb-4 flex gap-2">
        {Object.entries(FILTERS).map(([k, f]) => (
          <button key={k} onClick={() => setFilter(k)}
            className={`rounded-xl px-4 py-2 text-sm font-medium transition ${filter === k ? 'bg-cyan-400 text-navy-900' : 'bg-white/5 text-slate-300 hover:bg-white/10'}`}>
            {f.label}
          </button>
        ))}
      </div>
      <section className="card p-5"><ActivityList items={items} /></section>
    </>
  );
}
