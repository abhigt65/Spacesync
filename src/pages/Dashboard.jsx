import { Link } from 'react-router-dom';
import { BAY, useSite } from '../site';
import PageHeader from '../components/PageHeader';
import Devices from '../components/Devices';
import Events from '../components/Events';

export default function Dashboard() {
  const site = useSite();
  const count = (list, status) => list.filter((s) => s.status === status).length;
  const zones = [...new Set(site.slots.map((s) => s.zone))].sort();
  const figures = [['Total slots', site.slots.length], ['Available', count(site.slots, 'available')],
    ['Occupied', site.slots.filter((s) => s.full || s.status === 'occupied').length], ['Reserved', count(site.slots, 'reserved')], ['Active vehicles', site.active ?? '—']];
  const check = count(site.slots, 'attention');

  return (
    <>
      <PageHeader title="Dashboard" action={<Link to="/live" className="btn-primary">Open live parking</Link>} />
      {site.error && <p role="alert" className="notice">{site.error}</p>}
      <dl className="mb-8 grid grid-cols-2 gap-y-4 border-y border-white/10 py-5 sm:grid-cols-5">
        {figures.map(([label, value]) => (
          <div key={label}><dt className="text-sm text-slate-400">{label}</dt><dd className="figure">{site.error ? '—' : value}</dd></div>
        ))}
      </dl>
      {check > 0 && <p className="mb-6 text-sm text-orange-300">{check} slot{check > 1 ? 's need' : ' needs'} verification. <Link to="/live" className="underline">View</Link></p>}
      <div className="grid gap-10 lg:grid-cols-[3fr_2fr]">
        <div className="space-y-10">
          <section>
            <h2 className="section">Availability by zone</h2>
            {zones.map((z) => {
              const list = site.slots.filter((s) => s.zone === z);
              return (
                <div key={z} className="mb-4">
                  <p className="mb-1.5 flex justify-between text-sm"><span>Zone {z}</span><span className="text-slate-400">{count(list, 'available')} of {list.length} free</span></p>
                  <div className="flex h-2 gap-0.5">
                    {list.map((s) => <span key={s.id} title={`${s.id}: ${BAY[s.status].label}`} className="flex-1 rounded-sm" style={{ background: BAY[s.status].color }} />)}
                  </div>
                </div>
              );
            })}
          </section>
          <section><h2 className="section">Cameras and sensors</h2><Devices site={site} /></section>
        </div>
        <section>
          <h2 className="section">Recent activity</h2>
          <Events items={site.activity.slice(0, 8)} />
        </section>
      </div>
    </>
  );
}
