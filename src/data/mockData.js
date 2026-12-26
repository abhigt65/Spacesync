export const ZONES = [
  { id: 'A', name: 'Zone A', label: 'Ground floor, main gate' },
  { id: 'B', name: 'Zone B', label: 'Level 1, mall side' },
  { id: 'C', name: 'Zone C', label: 'Level 2, open deck' },
];

export const STATUS = {
  available: { label: 'Available', cls: 'bg-emerald-500/15 border-emerald-400 text-emerald-300', dot: 'bg-emerald-400', bar: 'bg-emerald-400' },
  occupied: { label: 'Occupied', cls: 'bg-red-500/15 border-red-400 text-red-300', dot: 'bg-red-500', bar: 'bg-red-500' },
  reserved: { label: 'Reserved', cls: 'bg-yellow-400/15 border-yellow-400 text-yellow-300', dot: 'bg-yellow-400', bar: 'bg-yellow-400' },
  unknown: { label: 'Offline', cls: 'bg-slate-500/15 border-slate-500 text-slate-400', dot: 'bg-slate-500', bar: 'bg-slate-500' },
};

export const VEHICLE_TYPES = ['Car', 'SUV', 'Bike', 'Van', 'EV'];
const SLOTS_PER_ZONE = 12; // 2 rows x 6 columns

export function generateSlots() {
  const slots = [];
  ZONES.forEach((zone, zi) => {
    for (let i = 1; i <= SLOTS_PER_ZONE; i++) {
      const n = zi * SLOTS_PER_ZONE + i;
      let status = 'available';
      if ((n * 7) % 5 < 2) status = 'occupied';
      else if (n % 9 === 0) status = 'reserved';
      if (n === 17 || n === 30) status = 'unknown'; // offline sensors
      slots.push({
        id: `${zone.id}-${String(i).padStart(2, '0')}`,
        zone: zone.id,
        number: i,
        row: i <= 6 ? 0 : 1,
        col: (i - 1) % 6,
        status,
        vehicle: status === 'occupied' ? { number: `TN58AB${1000 + n * 37}`, type: n % 4 === 0 ? 'SUV' : 'Car' } : null,
      });
    }
  });
  return slots;
}

const ago = (m) => new Date(Date.now() - m * 60000).toISOString();

export const seedActivity = () => [
  { id: 1, type: 'parked', text: 'TN58 AB 1259 parked at A-02', time: ago(2) },
  { id: 2, type: 'reserved', text: 'Slot B-09 reserved for 3 hours', time: ago(9) },
  { id: 3, type: 'left', text: 'TN58 AB 1481 left C-05', time: ago(17) },
  { id: 4, type: 'parked', text: 'TN58 AB 1777 parked at B-04', time: ago(26) },
  { id: 5, type: 'cancelled', text: 'Reservation for C-11 cancelled', time: ago(41) },
  { id: 6, type: 'parked', text: 'TN58 AB 1962 parked at C-07', time: ago(58) },
  { id: 7, type: 'left', text: 'TN58 AB 1073 left A-10', time: ago(75) },
];
