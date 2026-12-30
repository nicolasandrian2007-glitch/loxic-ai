import { useHealth, type Connection } from "./useHealth";

const STATUS = {
  connecting: { label: "Menghubungkan…", dot: "bg-muted" },
  online: { label: "Terhubung", dot: "bg-ok" },
  offline: { label: "Tidak terhubung", dot: "bg-bad" },
} as const;

export default function App() {
  const connection = useHealth();
  const status = STATUS[connection.state];

  return (
    <div className="min-h-screen">
      <header className="flex items-center justify-between border-b border-line px-6 py-4">
        <span className="font-semibold">LOXIC.AI</span>
        <span role="status" className="flex items-center gap-2 text-sm text-muted">
          <span aria-hidden="true" className={`size-2 rounded-full ${status.dot}`} />
          {status.label}
        </span>
      </header>

      <main className="mx-auto max-w-2xl px-6 py-16">
        <h1 className="text-3xl font-semibold">Workspace riset dan penulisan akademik</h1>
        <p className="mt-3 text-muted">
          Aplikasi berjalan di komputer ini. Fitur proyek akan hadir di tahap berikutnya.
        </p>
        <BackendPanel connection={connection} />
      </main>
    </div>
  );
}

function BackendPanel({ connection }: { connection: Connection }) {
  return (
    <section className="mt-10 rounded-lg border border-line bg-panel p-6">
      <h2 className="font-medium">Backend lokal</h2>
      {connection.state === "online" && (
        <dl className="mt-4 grid grid-cols-[8rem_1fr] gap-y-2 text-sm">
          <dt className="text-muted">Versi</dt>
          <dd>{connection.health.version}</dd>
          <dt className="text-muted">Python</dt>
          <dd>{connection.health.python}</dd>
        </dl>
      )}
      {connection.state === "connecting" && (
        <p className="mt-4 text-sm text-muted">Menghubungi backend…</p>
      )}
      {connection.state === "offline" && (
        <p className="mt-4 text-sm text-bad">
          Backend tidak merespons. Tutup aplikasi, lalu jalankan kembali start.bat.
        </p>
      )}
    </section>
  );
}
