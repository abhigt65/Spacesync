import { useState } from 'react';
import { useParking } from '../context/ParkingContext';
import { NavLink, Outlet } from 'react-router-dom';
import { LayoutDashboard, Video, Car, MapPin, CalendarCheck, History, Menu, X, ParkingSquare } from 'lucide-react';

const links = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/live', label: 'Live Parking', icon: Video },
  { to: '/allocate', label: 'Auto / Manual Park', icon: ParkingSquare },
  { to: '/park', label: 'Vehicle Parking', icon: Car },
  { to: '/find', label: 'Find My Vehicle', icon: MapPin },
  { to: '/booking', label: 'Booking', icon: CalendarCheck },
  { to: '/activity', label: 'Activity', icon: History },
];

const Brand = () => (
  <div className="flex items-center gap-2.5">
    <span className="grid h-9 w-9 place-items-center rounded-xl bg-cyan-400 text-navy-900"><ParkingSquare size={20} /></span>
    <span className="text-lg font-bold tracking-tight">Space<span className="text-cyan-300">sync</span></span>
  </div>
);

export default function Layout() {
  const [open, setOpen] = useState(false);
  const { activeAllocation } = useParking();
  const findVehiclePath = activeAllocation?.registration_number
    ? `/find?vehicle=${encodeURIComponent(activeAllocation.registration_number)}`
    : '/find';
  return (
    <div className="min-h-screen lg:pl-64">
      <aside className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-white/10 bg-navy-800 p-5 transition-transform lg:translate-x-0 ${open ? 'translate-x-0' : '-translate-x-full'}`}>
        <div className="mb-8 flex items-center justify-between">
          <Brand />
          <button className="lg:hidden" onClick={() => setOpen(false)} aria-label="Close menu"><X size={20} /></button>
        </div>
        <nav className="flex flex-col gap-1">
          {links.map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to === '/find' ? findVehiclePath : to} end={end} onClick={() => setOpen(false)}
              className={({ isActive }) => `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition ${isActive ? 'bg-cyan-400/15 text-cyan-300' : 'text-slate-400 hover:bg-white/5 hover:text-white'}`}>
              <Icon size={18} /> {label}
            </NavLink>
          ))}
        </nav>
        <div className="mt-auto rounded-xl border border-white/10 bg-white/5 p-3">
          <p className="text-xs text-slate-400">Data connection</p>
          <p className="mt-1 flex items-center gap-2 text-xs font-semibold text-amber-300">
            <span className="h-2 w-2 rounded-full bg-amber-400" />
            Demo simulator · local data
          </p>
        </div>
      </aside>

      {open && <div className="fixed inset-0 z-30 bg-black/60 lg:hidden" onClick={() => setOpen(false)} />}

      <header className="sticky top-0 z-20 flex items-center gap-3 border-b border-white/10 bg-navy-800/90 px-4 py-3 backdrop-blur lg:hidden">
        <button onClick={() => setOpen(true)} aria-label="Open menu"><Menu size={22} /></button>
        <Brand />
      </header>

      <main className="mx-auto max-w-7xl p-4 sm:p-6 lg:p-8"><Outlet /></main>
    </div>
  );
}
