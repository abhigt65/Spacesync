const tones = {
  cyan: 'bg-cyan-400/10 text-cyan-300',
  green: 'bg-emerald-400/10 text-emerald-300',
  red: 'bg-red-400/10 text-red-300',
  yellow: 'bg-yellow-400/10 text-yellow-300',
};

export default function StatCard({ label, value, icon: Icon, tone = 'cyan' }) {
  return (
    <div className="card flex items-center gap-4 p-5">
      <div className={`rounded-xl p-3 ${tones[tone]}`}><Icon size={24} /></div>
      <div>
        <p className="text-sm text-slate-400">{label}</p>
        <p className="text-3xl font-bold">{value}</p>
      </div>
    </div>
  );
}
