import { useMemo } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowLeft, CarFront, CircleCheck, MapPin, Navigation, ShieldCheck } from 'lucide-react';
import IsoGarage from '../components/IsoGarage';
import PageHeader from '../components/PageHeader';
import { useSite } from '../site';

/**
 * Driver-facing screen opened after the entrance QR is scanned.
 * It deliberately lives inside the existing SpaceSync React app and outside
 * the staff navigation layout.
 */
export default function CustomerSession() {
  const site = useSite();
  const navigate = useNavigate();
  const session = useMemo(() => {
    try { return JSON.parse(localStorage.getItem('spacesync-customer-parking') || 'null'); }
    catch { return null; }
  }, []);
  const target = session?.actual_slot_id || session?.slot_id;

  if (!session) {
    return (
      <main className="mx-auto min-h-screen max-w-3xl p-5 sm:p-8">
        <div className="card p-6">
          <h1 className="text-2xl font-bold">SpaceSync parking</h1>
          <p className="mt-2 text-sm text-slate-300">No active QR parking session was found on this device. Please scan the QR displayed at the parking entrance again.</p>
          <Link className="btn-primary mt-5 inline-flex" to="/">Return to SpaceSync</Link>
        </div>
      </main>
    );
  }

  return (
    <main className="mx-auto min-h-screen max-w-5xl p-4 sm:p-7">
      <header className="mb-7 flex items-center justify-between">
        <Link to="/" className="text-lg font-bold tracking-tight">Space<span className="text-cyan-300">Sync</span></Link>
        <span className="rounded-full border border-cyan-300/20 bg-cyan-300/10 px-3 py-1 text-xs text-cyan-200">Driver parking</span>
      </header>
      <PageHeader title="Your parking slot is ready" subtitle="The entrance QR has been verified and SpaceSync assigned your parking space." />
      <section className="card mb-6 grid gap-5 p-5 sm:grid-cols-[1fr_auto] sm:items-center sm:p-6">
        <div>
          <p className="text-sm text-slate-400">Assigned parking slot</p>
          <p className="mt-1 text-5xl font-bold tracking-tight text-cyan-300">{target}</p>
          <p className="mt-2 text-sm text-slate-300">{session.floor || 'Floor'} · Zone {session.zone || String(target).charAt(0)}</p>
          <p className="mt-3 text-sm text-slate-400">Vehicle: {session.registration_number || 'Vehicle detected at entrance'}</p>
        </div>
        <div className="rounded-2xl border border-emerald-300/20 bg-emerald-300/10 p-4 text-emerald-200">
          <CircleCheck size={28} />
          <p className="mt-2 font-semibold">Slot assigned</p>
          <p className="mt-1 text-xs text-emerald-100/70">QR session accepted</p>
        </div>
      </section>
      <section className="mb-6">
        <div className="mb-3 flex items-center gap-2">
          <Navigation className="text-cyan-300" size={19} />
          <h2 className="font-semibold">Route to your parking slot</h2>
        </div>
        <div className="stage min-h-[320px]">
          <IsoGarage slots={site.slots} targetId={target} />
        </div>
        <p className="mt-3 text-xs text-slate-400">Follow the highlighted route and signs inside the facility. This is the configured demo layout; real indoor turn-by-turn guidance requires a surveyed facility route map.</p>
      </section>
      <section className="card p-5">
        <div className="flex items-start gap-3">
          <ShieldCheck className="mt-0.5 text-amber-300" size={21} />
          <div>
            <h2 className="font-semibold">Parking verification</h2>
            <p className="mt-1 text-sm text-slate-300">After you park, the inside camera and slot sensor must confirm the actual bay. Your assigned slot is not marked as verified until those checks are received.</p>
            <p className="mt-2 text-xs text-amber-200">Current status: ${session.verification_status === "verified" ? "Verified" : "Waiting for camera and sensor verification"}</p>
          </div>
        </div>
      </section>
      <div className="mt-6 flex flex-wrap gap-3">
        <button className="btn-primary" onClick={() => navigate('/find') }><MapPin size={17} /> Find My Car</button>
        <Link className="btn-ghost" to="/"><ArrowLeft size={17} /> Back to SpaceSync</Link>
      </div>
      <p className="mt-5 text-center text-xs text-slate-500">SpaceSync · Demo parking workflow</p>
    </main>
  );
}
