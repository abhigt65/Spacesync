/** Frame around the demo layout views. It is not a camera feed and does not look like one. */
export default function CctvPanel({ title, children }) {
  return (
    <div className="stage">
      <p className="mb-3 text-sm text-slate-400">{title}</p>
      {children}
    </div>
  );
}
