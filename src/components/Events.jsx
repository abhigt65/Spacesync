export default function Events({ items }) {
  if (!items.length) return <p className="text-sm text-slate-400">Nothing has happened yet.</p>;
  return (
    <ul className="divide-y divide-white/5 text-sm">
      {items.map((e, i) => (
        <li key={`${e.at}-${i}`} className="flex justify-between gap-4 py-2.5">
          <span>{e.text}</span>
          <time className="shrink-0 text-slate-500">{new Date(e.at).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })}</time>
        </li>
      ))}
    </ul>
  );
}
