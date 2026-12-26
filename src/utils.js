export const normalizePlate = (p = '') => p.replace(/[^a-z0-9]/gi, '').toUpperCase();

export const formatPlate = (p = '') =>
  p.replace(/^([A-Z]{2}\d{2})([A-Z]{1,3})(\d{1,4})$/, '$1 $2 $3');

export function timeAgo(iso) {
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return 'just now';
  const m = Math.floor(s / 60);
  if (m < 60) return `${m} min ago`;
  const h = Math.floor(m / 60);
  if (h < 24) return `${h} hr ago`;
  return new Date(iso).toLocaleDateString();
}
