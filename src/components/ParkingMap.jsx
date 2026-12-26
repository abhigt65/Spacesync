import { ZONES } from '../data/mockData';
import { buildIndoorRoute, slotLayout } from '../navigation';

const FILL = { available: '#10b98122', occupied: '#ef444433', reserved: '#facc1522', unknown: '#64748b22' };
const STROKE = { available: '#34d399', occupied: '#f87171', reserved: '#facc15', unknown: '#64748b' };
const W = 80, H = 70, GAP = 20, X0 = 40, FLOOR_STEP = 250, LANE_Y = 130, RAMP_X = 640;

function slotCoordinates(slot) {
  const layout = slotLayout(slot);
  return {
    ...layout,
    x: X0 + layout.column * (W + GAP),
    y: layout.floorIndex * FLOOR_STEP + (layout.row === 0 ? 20 : 170),
  };
}

function roundedRoutePath(points) {
  if (!points?.length) return '';
  if (points.length < 3) return points.map((point, index) => `${index ? 'L' : 'M'} ${point.x} ${point.y}`).join(' ');
  let path = `M ${points[0].x} ${points[0].y}`;
  for (let index = 1; index < points.length - 1; index += 1) {
    const previous = points[index - 1], corner = points[index], next = points[index + 1];
    const inLength = Math.hypot(corner.x - previous.x, corner.y - previous.y);
    const outLength = Math.hypot(next.x - corner.x, next.y - corner.y);
    const radius = Math.min(18, inLength / 3, outLength / 3);
    const before = { x: corner.x + (previous.x - corner.x) * radius / inLength, y: corner.y + (previous.y - corner.y) * radius / inLength };
    const after = { x: corner.x + (next.x - corner.x) * radius / outLength, y: corner.y + (next.y - corner.y) * radius / outLength };
    path += ` L ${before.x} ${before.y} Q ${corner.x} ${corner.y} ${after.x} ${after.y}`;
  }
  const last = points[points.length - 1];
  return `${path} L ${last.x} ${last.y}`;
}

export default function ParkingMap({ slots = [], targetId, route, showRoute = true, routeRequired = false, vehicleRegistration, onSelect }) {
  const zones = [...new Set([...ZONES.map((zone) => zone.id), ...slots.map((slot) => slot.zone)])];
  const target = slots.find((slot) => slot.id === targetId)
    || (targetId ? { id: targetId, zone: String(targetId).match(/^[A-Za-z]+/)?.[0] || 'A' } : null);
  const activeRoute = !showRoute ? null : route?.points?.length ? route : routeRequired ? null : buildIndoorRoute(target);
  const pathD = roundedRoutePath(activeRoute?.points);
  const height = Math.max(1, zones.length) * FLOOR_STEP;

  return (
    <svg viewBox={`0 0 700 ${height}`} className="w-full rounded-xl border border-white/10 bg-[#050b1e]" role="img" aria-label={activeRoute ? `Indoor route from ${activeRoute.entrance} to ${targetId}` : 'Indoor parking layout with live slot statuses'}>
      <defs>
        <filter id="parking-route-glow" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="4" result="blur" /><feMerge><feMergeNode in="blur" /><feMergeNode in="SourceGraphic" /></feMerge></filter>
        <marker id="parking-route-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M 0 0 L 10 5 L 0 10 z" fill="#67e8f9" />
        </marker>
      </defs>
      {zones.map((zoneId, index) => {
        const floorY = index * FLOOR_STEP;
        const laneY = floorY + LANE_Y;
        const floor = slots.find((slot) => slot.zone === zoneId)?.floor || ZONES.find((zone) => zone.id === zoneId)?.label.split(',')[0] || `Floor ${index + 1}`;
        return (
          <g key={zoneId}>
            <text x="12" y={floorY + 16} fill="#94a3b8" fontSize="11">{zoneId} · {floor}</text>
            <rect x="0" y={laneY - 30} width={RAMP_X + 15} height="60" fill="#0f1a3d" />
            <text x="320" y={laneY + 4} textAnchor="middle" fill="#475569" fontSize="10" letterSpacing="5">ZONE {zoneId} DRIVING AISLE</text>
            {slots.filter((slot) => slot.zone === zoneId).map((slot) => {
              const position = slotCoordinates(slot);
              const isTarget = slot.id === targetId;
              const status = String(slot.status || 'unknown').toLowerCase();
              const canSelect = Boolean(onSelect) && status === 'available';
              return (
                <g key={slot.id} role={canSelect ? 'button' : undefined} tabIndex={canSelect ? 0 : undefined}
                  aria-label={canSelect ? `Select available slot ${slot.id}` : undefined}
                  onClick={canSelect ? () => onSelect(slot.id) : undefined}
                  onKeyDown={canSelect ? (event) => {
                    if (event.key === 'Enter' || event.key === ' ') {
                      event.preventDefault();
                      onSelect(slot.id);
                    }
                  } : undefined}
                  style={canSelect ? { cursor: 'pointer' } : undefined}>
                  <rect x={position.x} y={position.y} width={W} height={H} rx="8"
                    fill={isTarget ? '#22d3ee55' : FILL[status] || FILL.unknown}
                    stroke={isTarget ? '#22d3ee' : STROKE[status] || STROKE.unknown}
                    strokeWidth={isTarget ? 3 : 1.5} className={isTarget ? 'animate-pulse' : ''}
                    opacity={target && !isTarget ? 0.55 : 1} />
                  <text x={position.x + W / 2} y={position.y + H / 2 + 4} textAnchor="middle" fill="#e2e8f0" fontSize="12" fontWeight="600">{slot.id}</text>
                  {isTarget && <text x={position.x + W / 2} y={position.y + H / 2 + 19} textAnchor="middle" fill="#67e8f9" fontSize="9" fontWeight="700">{vehicleRegistration || 'YOUR VEHICLE'}</text>}
                </g>
              );
            })}
          </g>
        );
      })}
      {zones.length > 1 && <g>
        <path d={`M ${RAMP_X} ${LANE_Y} V ${LANE_Y + (zones.length - 1) * FLOOR_STEP}`} fill="none" stroke="#475569" strokeWidth="14" strokeLinecap="round" />
        <path d={`M ${RAMP_X} ${LANE_Y} V ${LANE_Y + (zones.length - 1) * FLOOR_STEP}`} fill="none" stroke="#94a3b8" strokeWidth="1.5" strokeDasharray="5 5" />
        <text x={RAMP_X - 8} y={LANE_Y - 10} textAnchor="end" fill="#94a3b8" fontSize="9">CONNECTED RAMP</text>
      </g>}
      {showRoute && <text x="2" y={LANE_Y + 18} fill="#22d3ee" fontSize="9">ENTRANCE</text>}
      {pathD && <path id="assigned-route" d={pathD} fill="none" stroke="#22d3ee" strokeWidth="5" strokeDasharray="12 8" strokeLinecap="round" strokeLinejoin="round" markerMid="url(#parking-route-arrow)" markerEnd="url(#parking-route-arrow)" filter="url(#parking-route-glow)" className="map-path" />}
      {pathD && <circle r="7" fill="#a5f3fc" stroke="#083344" strokeWidth="3">
        <animateMotion dur="6s" repeatCount="indefinite" path={pathD} />
      </circle>}
      {showRoute && <circle cx="14" cy={LANE_Y} r="6" fill="#22d3ee" />}
    </svg>
  );
}
