import { ZONES } from './data/mockData';

const AISLE_START_X = 14;
const RAMP_X = 640;
const SLOT_CENTER_X = 80;
const COLUMN_SPACING = 100;
const AISLE_Y = 130;
const FLOOR_SPACING = 250;
const SLOT_APPROACH_OFFSET = 40;

export function slotLayout(slot) {
  const match = String(slot?.id || slot?.slot_id || '').match(/(\d+)$/);
  const number = match ? Number(match[1]) : 0;
  const row = Number.isInteger(slot?.row) ? slot.row : (number ? Math.floor((number - 1) / 6) : 0);
  const column = Number.isInteger(slot?.column) ? slot.column
    : Number.isInteger(slot?.col) ? slot.col : (number ? (number - 1) % 6 : 0);
  return { row, column, floorIndex: ZONES.findIndex((zone) => zone.id === slot?.zone) };
}

export function buildIndoorRoute(slot) {
  const { row, column, floorIndex } = slotLayout(slot);
  if (!slot?.id || floorIndex < 0 || row < 0 || row > 1 || column < 0 || column > 5) return null;
  const laneY = AISLE_Y + floorIndex * FLOOR_SPACING;
  const targetX = SLOT_CENTER_X + column * COLUMN_SPACING;
  const targetY = laneY + (row === 0 ? -SLOT_APPROACH_OFFSET : SLOT_APPROACH_OFFSET);
  const points = [{ x: AISLE_START_X, y: AISLE_Y, kind: 'entrance', zone: 'A' }];
  const steps = ['Start at the main entrance in Zone A.'];
  if (floorIndex === 0) {
    points.push({ x: targetX, y: AISLE_Y, kind: 'aisle', zone: 'A' });
    steps.push('Follow the Zone A driving aisle to the assigned bay.');
  } else {
    points.push({ x: RAMP_X, y: AISLE_Y, kind: 'aisle', zone: 'A' });
    for (let nextFloor = 1; nextFloor <= floorIndex; nextFloor += 1) {
      const zone = ZONES[nextFloor].id;
      points.push({ x: RAMP_X, y: AISLE_Y + nextFloor * FLOOR_SPACING, kind: 'ramp', zone });
      steps.push(`Take the connected ramp to Zone ${zone}.`);
    }
    points.push({ x: targetX, y: laneY, kind: 'aisle', zone: ZONES[floorIndex].id });
    steps.push(`Follow the Zone ${ZONES[floorIndex].id} driving aisle to the assigned bay.`);
  }
  points.push({ x: targetX, y: targetY, kind: 'bay_entry', zone: ZONES[floorIndex].id });
  steps.push(`Turn into Slot ${slot.id}.`);
  const distance_units = points.slice(1).reduce((distance, point, index) => {
    const previous = points[index];
    return distance + Math.hypot(point.x - previous.x, point.y - previous.y);
  }, 0);
  return { entrance: 'Main entrance, Zone A', distance_units: Math.round(distance_units * 100) / 100, points, steps };
}
