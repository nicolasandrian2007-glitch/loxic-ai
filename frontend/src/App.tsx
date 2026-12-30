import ProjectList from "./ProjectList";
import ProjectView from "./ProjectView";
import { useHealth } from "./useHealth";
import { useProjectId } from "./useRoute";

const STATUS = {
  connecting: { label: "Menghubungkan…", dot: "bg-muted" },
  online: { label: "Terhubung", dot: "bg-ok" },
  offline: { label: "Tidak terhubung", dot: "bg-bad" },
} as const;

export default function App() {
  const connection = useHealth();
  const projectId = useProjectId();
  const status = STATUS[connection.state];

  return (
    <div className="min-h-screen">
      <header className="flex items-center justify-between border-b border-line px-6 py-4">
        <a href="#/" className="font-semibold">
          LOXIC.AI
        </a>
        <span role="status" className="flex items-center gap-2 text-sm text-muted">
          <span aria-hidden="true" className={`size-2 rounded-full ${status.dot}`} />
          {status.label}
        </span>
      </header>

      <main className="mx-auto max-w-4xl px-6 py-10">
        {connection.state === "offline" && (
          <p role="alert" className="mb-6 text-sm text-bad">
            Backend tidak merespons. Tutup aplikasi, lalu jalankan kembali start.bat.
          </p>
        )}
        {/* Mounting only once connected also reloads the data after a reconnect. */}
        {connection.state === "online" &&
          (projectId === null ? <ProjectList /> : <ProjectView key={projectId} projectId={projectId} />)}
      </main>
    </div>
  );
}
