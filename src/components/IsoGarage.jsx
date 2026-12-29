/* Isometric garage drawn from the complete slot list supplied by useSite. */
import { BAY } from '../site';

const S = 34, COS = 0.866, SIN = 0.5;
const COL = 1.3, BAY_D = 2, LANE = 1.5, BLOCK = BAY_D * 2 + LANE + 0.7;
const iso = (x, y, z = 0) => [(x - y) * COS * S, (x + y) * SIN * S - z * S];
const pts = (list) => list.map((p) => iso(...p).join(',')).join(' ');
const floorRect = (x, y, w, d) => pts([[x, y], [x + w, y], [x + w, y + d], [x, y + d]]);

function Box({ x, y, w, d, z0, z1, top, side, front }) {
  return <><polygon points={pts([[x, y + d, z0], [x + w, y + d, z0], [x + w, y + d, z1], [x, y + d, z1]])} fill={front} /><polygon points={pts([[x + w, y, z0], [x + w, y + d, z0], [x + w, y + d, z1], [x + w, y, z1]])} fill={side} /><polygon points={pts([[x, y, z1], [x + w, y, z1], [x + w, y + d, z1], [x, y + d, z1]])} fill={top} /></>;
}

function Car({ x, y, mine }) {
  const paint = mine ? ['#67e8f9', '#0891b2', '#0e7490'] : ['#cbd5e1', '#64748b', '#475569'];
  return <g pointerEvents="none"><polygon points={floorRect(x + 0.08, y + 0.1, 0.9, 1.7)} fill="#000" opacity="0.4" /><Box x={x} y={y} w={0.82} d={1.6} z0={0.08} z1={0.36} top={paint[0]} side={paint[1]} front={paint[2]} /><Box x={x + 0.08} y={y + 0.4} w={0.66} d={0.75} z0={0.36} z1={0.62} top={paint[0]} side="#0f172a" front="#1e293b" /></g>;
}

export default function IsoGarage({ slots = [], selectedId, targetId, onSelect }) {
  if (!slots.length) return <p className="py-16 text-center text-sm text-slate-400">No parking slots to show. Check that the facility API returns its full slots list.</p>;
  const zoneOf = (s) => String(s.zone ?? s.zone_id ?? s.floor ?? 'Unassigned');
  const zones = [...new Set(slots.map(zoneOf))].sort((a, b) => a.localeCompare(b, undefined, { numeric: true }));
  const place = slots.map((s) => {
    const id = String(s.id ?? '');
    const n = Number(id.match(/(\d+)$/)?.[1] || 1) - 1;
    const row = Number.isFinite(Number(s.row)) ? Number(s.row) : Math.floor(n / 6);
    const column = Number.isFinite(Number(s.column)) ? Number(s.column) : n % 6;
    const top = zones.indexOf(zoneOf(s)) * BLOCK;
    return { ...s, id, row, x: column * COL, y: top + (row ? BAY_D + LANE : 0), lane: top + BAY_D + LANE / 2 };
  }).sort((a, b) => a.x + a.y - (b.x + b.y));
  const width = Math.max(...place.map((s) => s.x)) + COL;
  const depth = zones.length * BLOCK - 0.7;
  const target = place.find((s) => s.id === targetId);
  const route = target && pts([[-0.9, -0.6], [-0.9, target.lane], [target.x + COL / 2, target.lane], [target.x + COL / 2, target.y + BAY_D / 2]]);
  const corners = [iso(-1.8, -1.2), iso(width + 0.4, -1.2, 1), iso(width + 0.4, depth + 1), iso(-1.8, depth + 1)];
  const minX = corners[3][0] - 10, maxX = corners[1][0] + 10, minY = corners[0][1] - 40, maxY = corners[2][1] + 20;

  return <div className="overflow-x-auto"><svg viewBox={`${minX} ${minY} ${maxX - minX} ${maxY - minY}`} className="mx-auto block w-full min-w-[620px] max-w-5xl" role="group" aria-label={`Isometric parking garage showing ${zones.length} zones and ${slots.length} slots`}>
    <Box x={-1.6} y={-0.9} w={width + 1.9} d={depth + 1.5} z0={-0.35} z1={0} top="#121c31" side="#0a111f" front="#070d18" />
    <polygon points={floorRect(-1.45, -0.7, 1.1, depth + 1.1)} fill="#0b1222" />
    {zones.map((z, i) => <g key={z}><polygon points={floorRect(-0.4, i * BLOCK + BAY_D, width + 0.4, LANE)} fill="#0b1222" /><polyline points={pts([[0, i * BLOCK + BAY_D + LANE / 2], [width, i * BLOCK + BAY_D + LANE / 2]])} stroke="#3b4a68" strokeDasharray="8 8" fill="none" /><text transform={`translate(${iso(width + 0.1, i * BLOCK + BAY_D + LANE / 2).join(' ')})`} fill="#a5b4cf" fontSize="15" fontWeight="700">Zone {z}</text></g>)}
    {place.map((s) => {
      const color = BAY[s.status]?.color || BAY.unknown.color;
      const chosen = s.id === selectedId || s.id === targetId;
      const select = () => onSelect?.(s.id);
      return <g key={s.id} role="button" tabIndex={0} aria-label={`Slot ${s.id}, ${BAY[s.status]?.label || 'Unknown'}`} aria-pressed={chosen} onClick={select} onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); select(); } }} className="iso-bay">
        <polygon points={floorRect(s.x + 0.07, s.y + 0.05, COL - 0.14, BAY_D - 0.1)} fill={color} fillOpacity={chosen ? 0.45 : 0.14} stroke={chosen ? '#fff' : color} strokeWidth={chosen ? 2.5 : 1.2} />
        <text transform={`translate(${iso(s.x + COL / 2, s.row ? s.y + BAY_D - 0.15 : s.y + 0.35).join(' ')})`} textAnchor="middle" fill="#e2e8f0" fontSize="11" fontWeight="600">{s.id}</text>
      </g>;
    })}
    {route && <polyline points={route} fill="none" stroke="#38d5f0" strokeWidth="4" strokeLinejoin="round" strokeDasharray="10 7" className="map-path" pointerEvents="none" />}
    {place.filter((s) => s.status === 'occupied' || s.full).map((s) => <Car key={s.id} x={s.x + 0.24} y={s.y + 0.2} mine={s.id === targetId} />)}
    {target && <g transform={`translate(${iso(target.x + COL / 2, target.y + BAY_D / 2, 1.3).join(' ')})`} pointerEvents="none"><path d="M0 0 -9 -16a11 11 0 1 1 18 0Z" fill="#38d5f0" /><circle cy="-21" r="4" fill="#082f49" /></g>}
    <text transform={`translate(${iso(-0.9, -0.95).join(' ')})`} textAnchor="middle" fill="#38d5f0" fontSize="13" fontWeight="600">Entrance</text>
    <text transform={`translate(${iso(-0.9, depth + 0.9).join(' ')})`} textAnchor="middle" fill="#8a97b1" fontSize="13" fontWeight="600">Exit</text>
  </svg><ul className="mt-3 flex flex-wrap gap-x-5 gap-y-2 text-xs text-slate-300">{Object.values(BAY).map((b) => <li key={b.label} className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-sm" style={{ background: b.color }} />{b.label}</li>)}</ul></div>;
}
