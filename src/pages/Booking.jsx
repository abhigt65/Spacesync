import { useState } from 'react';
import { Link } from 'react-router-dom';
import { CalendarCheck, CircleCheck } from 'lucide-react';
import { useParking } from '../context/ParkingContext';
import { formatPlate, normalizePlate } from '../utils';
import PageHeader from '../components/PageHeader';

const TYPES = ['car', 'motorcycle', 'van', 'truck', 'bus', 'other'];

export default function Booking() {
  const { slots, selectedId, bookings, reserveSlot, cancelBooking } = useParking();
  const available = slots.filter((slot) => slot.status === 'available');
  const [form, setForm] = useState({ vehicle: '', vehicleType: 'car', duration: '60', slotId: selectedId || '' });
  const [busyBooking, setBusyBooking] = useState('');
  const [saving, setSaving] = useState(false);
  const [confirmed, setConfirmed] = useState(null);
  const [error, setError] = useState('');
  const set = (key) => (event) => setForm((current) => ({ ...current, [key]: event.target.value }));

  const cancelDemoBooking = (bookingId) => {
    setBusyBooking(bookingId);
    cancelBooking(bookingId);
    setBusyBooking('');
  };

  const submit = async (event) => {
    event.preventDefault();
    setSaving(true); setError(''); setConfirmed(null);
    try {
      const registration = normalizePlate(form.vehicle);
      if (registration.length < 4) throw new Error('Enter a valid vehicle registration number.');
      if (!form.slotId) throw new Error('Choose an available parking slot.');

      const booking = reserveSlot({ slotId: form.slotId, registration_number: registration, vehicle_type: form.vehicleType, duration_minutes: Number(form.duration) });
      if (!booking) throw new Error('That slot is no longer available. Choose another available slot.');
      setConfirmed(booking);
      setForm((current) => ({ ...current, slotId: '' }));
    } catch (e) { setError(e.message || 'The reservation could not be completed.'); }
    finally { setSaving(false); }
  };

  const activeLimit = 10;
  const activeCount = bookings.filter((booking) => ['active', 'in_use'].includes(booking.status)).length;
  const atLimit = activeCount >= activeLimit;

  return (
    <>
      <PageHeader title="Booking" subtitle="Demo reservations use simulated parking availability and stay in this browser." />
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-cyan-400/20 bg-gradient-to-r from-cyan-400/10 to-blue-500/5 p-4">
        <div><p className="text-xs uppercase tracking-wider text-slate-400">Demo active booking limit: {activeLimit}</p><p className="mt-1 text-xl font-bold text-cyan-200">{activeCount}/{activeLimit} Active Bookings</p></div>
        <p className="text-xs text-slate-400">Demo reservations update simulated slot counts and stay in this browser.</p>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <section className="card h-fit p-6">
          {confirmed ? (
            <>
              <div className="mb-4 flex items-center gap-2 text-emerald-300"><CircleCheck size={20} /> Reservation confirmed</div>
              <p className="text-sm text-slate-400">Booking ID</p>
              <p className="mb-4 text-2xl font-bold text-cyan-300">{confirmed.booking_id}</p>
              <dl className="grid grid-cols-2 gap-4 text-sm">
                {[["Slot", confirmed.slot_id], ["Vehicle", formatPlate(confirmed.registration_number)], ["Type", confirmed.vehicle_type], ["Zone", confirmed.zone], ["Floor", confirmed.floor || 'Not configured'], ["Status", 'Reserved']].map(([key, value]) => (
                  <div key={key}><dt className="text-xs text-slate-400">{key}</dt><dd className="font-medium">{value}</dd></div>
                ))}
              </dl>
              <Link to={`/find?vehicle=${encodeURIComponent(confirmed.registration_number)}`} className="btn-primary mt-6 w-full"><CalendarCheck size={16} /> Find my vehicle</Link>
              <button type="button" onClick={() => setConfirmed(null)} className="btn-ghost mt-2 w-full">Make another reservation</button>
            </>
          ) : (
            <form onSubmit={submit} className="space-y-4">
              <h2 className="font-semibold">New reservation</h2>
              <div>
                <label className="label" htmlFor="slot">Available slot</label>
                <select id="slot" required className="input" value={form.slotId} onChange={set('slotId')}>
                  <option value="">Choose an available slot</option>
                  {available.map((slot) => <option key={slot.id} value={slot.id}>{slot.id} · Zone {slot.zone}{slot.floor ? ` · ${slot.floor}` : ''}</option>)}
                </select>
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <div><label className="label" htmlFor="veh">Vehicle registration</label><input id="veh" required className="input uppercase" placeholder="TN58 AB 1234" value={form.vehicle} onChange={(event) => setForm((current) => ({ ...current, vehicle: event.target.value.toUpperCase() }))} /></div>
                <div><label className="label" htmlFor="vehicle-type">Vehicle type</label><select id="vehicle-type" className="input" value={form.vehicleType} onChange={set('vehicleType')}>{TYPES.map((type) => <option key={type} value={type}>{type[0].toUpperCase() + type.slice(1)}</option>)}</select></div>
              </div>
              <div><label className="label" htmlFor="duration">Reservation duration</label><select id="duration" className="input" value={form.duration} onChange={set('duration')}><option value="15">15 minutes</option><option value="30">30 minutes</option><option value="60">1 hour</option><option value="120">2 hours</option></select></div>
              {available.length === 0 && <p className="text-sm text-amber-200">No available slots are currently loaded.</p>}
              {atLimit && <p className="text-sm text-amber-200">You’ve reached the active booking limit. Cancel or complete a reservation before creating another.</p>}
              {error && <p role="alert" className="text-sm text-red-300">{error}</p>}
              <button className="btn-primary w-full" disabled={saving || atLimit || !available.length}>{saving ? 'Reserving…' : 'Confirm reservation'}</button>
            </form>
          )}
        </section>

        <section className="card h-fit p-6">
          <div className="mb-3"><h2 className="font-semibold">My demo bookings</h2></div>
          {bookings.length === 0 ? <p className="text-sm text-slate-400">No current or past demo bookings found.</p> : (
            <ul className="divide-y divide-white/5">
              {bookings.map((booking) => <li key={booking.booking_id || booking.id} className="flex items-center justify-between gap-3 py-3 text-sm">
                <div>
                  <p className="font-medium">{booking.slot_id || booking.slotId} <span className="text-slate-500">· {booking.booking_id || booking.id}</span></p>
                  <p className="text-xs text-slate-400">{booking.registration_number ? formatPlate(booking.registration_number) : 'Vehicle not linked'} · {booking.zone}{booking.floor ? ` · ${booking.floor}` : ''} · {booking.status}</p>
                  {booking.allocation_method && <p className="text-[10px] text-cyan-300">{booking.allocation_method === 'auto' ? 'Auto Park' : booking.allocation_method === 'manual' ? 'Manual Park' : 'Demo reservation'}</p>}
                </div>
                {booking.status === 'active' ? <button className="btn-ghost !px-3 !py-1.5 text-xs" disabled={busyBooking === (booking.booking_id || booking.id)} onClick={() => cancelDemoBooking(booking.booking_id || booking.id)}>{busyBooking === (booking.booking_id || booking.id) ? 'Cancelling…' : 'Cancel'}</button>
                  : <span className={`text-xs ${booking.status === 'in_use' ? 'text-emerald-300' : 'text-slate-400'}`}>{booking.status}</span>}
              </li>)}
            </ul>
          )}
        </section>
      </div>
    </>
  );
}
