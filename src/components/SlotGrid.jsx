import { Car, WifiOff, Check, Radio } from 'lucide-react';
import { STATUS } from '../data/mockData';

/** Interactive parking bay grid with a moving vehicle in the driving lane. */
export default function SlotGrid({ slots, selectedId, onSelect }) {
  const row = (r) => (
    <div className="grid grid-cols-6 gap-2 sm:gap-3">
      {slots.filter((s) => s.row === r).map((s) => {
        const st = STATUS[s.status];
        const canSelect = s.status === 'available';
        const selected = selectedId === s.id;
        return (
          <button key={s.id} type="button" title={`${s.id} · ${st.label}`} aria-label={`Slot ${s.id}, ${st.label}`}
            onClick={() => canSelect && onSelect?.(s.id)} aria-disabled={!canSelect}
            className={`parking-slot group relative flex aspect-[3/4] flex-col items-center justify-center gap-1 overflow-hidden rounded-lg border-2 text-[11px] font-semibold text-white sm:text-xs ${st.cls} ${canSelect ? 'cursor-pointer hover:-translate-y-1 hover:shadow-lg' : 'cursor-not-allowed'} ${selected ? 'selected-slot scale-[1.03] ring-2 ring-cyan-300 ring-offset-2 ring-offset-navy-900' : ''}`}>
            {s.status === 'occupied' && <Car size={19} className="parked-car drop-shadow" />}
            {s.status === 'unknown' && <WifiOff size={16} />}
            {s.status === 'reserved' && <span className="text-[9px] uppercase tracking-wider">RESERVED</span>}
            {selected && <Check size={15} className="absolute right-1 top-1" />}
            <span>{s.id}</span>
            {s.status === 'occupied' && <span className="text-[8px] font-medium opacity-75">OCCUPIED</span>}
            {s.status === 'available' && <span className="text-[8px] font-medium opacity-75">AVAILABLE</span>}
            {s.status === 'unknown' && <span className="text-[8px] font-medium opacity-75">OFFLINE</span>}
          </button>
        );
      })}
    </div>
  );

  return (
    <div className="space-y-0">
      {row(0)}
      <div className="parking-road relative my-3 flex h-14 items-center justify-center overflow-hidden rounded-lg border-y border-white/10">
        <div className="road-center-line" />
        <span className="relative z-10 rounded bg-[#08142b]/90 px-3 py-1 text-[9px] font-semibold tracking-[0.35em] text-slate-400">DRIVING LANE</span>
        <div className="road-vehicle" aria-hidden="true"><Car size={23} /></div>
        <div className="road-sensor"><Radio size={13} /></div>
      </div>
      {row(1)}
      <div className="mt-3 flex items-center justify-between text-[10px] text-slate-500">
        <span className="flex items-center gap-1.5"><span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" /> SENSOR FEED ACTIVE</span>
        <span>VEHICLE FLOW SIMULATED</span>
      </div>
    </div>
  );
}
