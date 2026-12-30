import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  AGENTS,
  errorMessage,
  forgetTasks,
  instructAgents,
  stopAgents,
  watchOffice,
  type AgentStep,
  type AgentTask,
  type Office,
  type Tab,
} from "./api";
import { button, field, primaryButton } from "./ui";

const TAB_NAMES: Record<Tab, string> = {
  dokumen: "Dokumen",
  tanya: "Tanya",
  sumber: "Sumber",
  template: "Template",
  tulis: "Tulis",
};
const STATES = { working: "Bekerja", waiting: "Menunggu Anda", idle: "Siap" } as const;
const DOTS = { working: "bg-ok", waiting: "bg-bad", idle: "bg-line" } as const;
const OUTCOMES: Record<AgentTask["state"], string> = {
  done: "Selesai",
  paused: "Menunggu persetujuan Anda",
  stopped: "Dihentikan",
  failed: "Tidak selesai",
};
const EXAMPLES = ["Susun draf Bab 2", "Carikan jurnal tentang topik proyek ini", "Dokumen apa saja yang ada?"];

type Props = { projectId: number; onShow: (tab: Tab) => void };

/** One instruction for all agents, and a live view of who is doing what. */
export default function OfficePanel({ projectId, onShow }: Props) {
  const [office, setOffice] = useState<Office | null>(null);
  const [lost, setLost] = useState(false);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(
    () =>
      watchOffice(
        projectId,
        (changed) => {
          setOffice(changed);
          setLost(false);
        },
        () => setLost(true),
      ),
    [projectId],
  );

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError(errorMessage(e));
    }
    setBusy(false);
  }

  const submit = (event: FormEvent) => {
    event.preventDefault();
    run(async () => {
      await instructAgents(projectId, text);
      setText("");
    });
  };

  if (office === null) {
    return lost && <p role="alert" className="mt-8 text-sm text-bad">Sambungan langsung ke agen terputus. Mencoba lagi…</p>;
  }
  const { running, waiting, history } = office;
  const blocked = busy || running !== null || office.elsewhere;

  return (
    <section className="mt-8">
      <h2 className="font-medium">Beri tugas</h2>
      <p className="mt-1 text-sm text-muted">
        Academic Manager membagi tugasnya ke agen lain. Yang perlu persetujuan Anda selalu ditanyakan dahulu.
      </p>
      <form onSubmit={submit} className="mt-3 flex gap-3">
        <input
          className={`${field} min-w-0 flex-1`}
          aria-label="Tugas untuk agen"
          placeholder="Contoh: susun draf Bab 2, tekankan sensor pH"
          value={text}
          minLength={2}
          maxLength={1000}
          required
          onChange={(event) => setText(event.target.value)}
        />
        <button className={primaryButton} disabled={blocked}>
          Kerjakan
        </button>
      </form>
      {history.length === 0 && running === null && (
        <div className="mt-3 flex flex-wrap gap-2">
          {EXAMPLES.map((example) => (
            <button key={example} type="button" className={button} onClick={() => setText(example)}>
              {example}
            </button>
          ))}
        </div>
      )}
      {office.elsewhere && (
        <p className="mt-3 text-sm text-muted">Para agen sedang bekerja di proyek lain. Tunggu sampai selesai.</p>
      )}
      {(error || lost) && (
        <p role="alert" className="mt-3 text-sm text-bad">
          {error ?? "Sambungan langsung ke agen terputus. Mencoba lagi…"}
        </p>
      )}

      <ul className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {office.agents.map((agent) => (
          <li
            key={agent.key}
            className={`rounded-lg border px-4 py-3 text-sm ${agent.state === "working" ? "border-ok bg-panel" : "border-line"}`}
          >
            <div className="flex items-center justify-between gap-3">
              <h3 className="font-medium">{AGENTS[agent.key].name}</h3>
              <span className="flex items-center gap-2 text-muted">
                <span aria-hidden="true" className={`size-2 rounded-full ${DOTS[agent.state]}`} />
                {STATES[agent.state]}
              </span>
            </div>
            <p className="mt-1 text-muted">{AGENTS[agent.key].job}</p>
            {agent.text && (
              <p className="mt-2 break-words">
                {agent.state === "idle" && <span className="text-muted">Terakhir: </span>}
                {agent.text}
                {agent.state === "working" && "…"}
              </p>
            )}
          </li>
        ))}
      </ul>

      {running && (
        <div className="mt-8">
          <div className="flex items-start justify-between gap-4">
            <div className="min-w-0">
              <h2 className="font-medium break-words">{running.title}</h2>
              <p className="mt-1 text-sm text-muted">
                <Elapsed since={running.started} />
                {running.total > 1 && `, ${running.done} dari ${running.total} bagian`}
              </p>
            </div>
            <button className={button} onClick={() => run(() => stopAgents(projectId))} disabled={busy || running.stopping}>
              {running.stopping ? "Menghentikan…" : "Hentikan"}
            </button>
          </div>
          <Steps steps={running.steps} live />
        </div>
      )}

      {waiting.length > 0 && (
        <div className="mt-8">
          <h2 className="font-medium">Menunggu Anda</h2>
          <ul className="mt-2 divide-y divide-line border-y border-line text-sm">
            {waiting.map((item) => (
              <li key={item.text} className="flex items-center justify-between gap-4 py-3">
                <p className="min-w-0 break-words">
                  {item.text} <span className="text-muted">({AGENTS[item.agent].name})</span>
                </p>
                <button className={button} onClick={() => onShow(item.tab)}>
                  Buka {TAB_NAMES[item.tab]}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      {history.length > 0 && (
        <div className="mt-8">
          <div className="flex items-center justify-between gap-4">
            <h2 className="font-medium">Riwayat tugas</h2>
            <button
              className={button}
              disabled={busy}
              onClick={() => {
                if (window.confirm("Hapus riwayat tugas?\n\nHasil pekerjaan para agen tidak ikut terhapus.")) run(() => forgetTasks(projectId));
              }}
            >
              Hapus riwayat
            </button>
          </div>
          <ul className="mt-2 divide-y divide-line border-y border-line text-sm">
            {history.map((task, index) => (
              <li key={task.id} className="py-3">
                <div className="flex items-start justify-between gap-4">
                  <div className="min-w-0">
                    <p className="break-words">{task.title}</p>
                    <p className={`mt-0.5 break-words ${task.state === "failed" ? "text-bad" : "text-muted"}`}>
                      {OUTCOMES[task.state]} ({duration(task.seconds)})
                      {task.note && `. ${task.note}`}
                    </p>
                  </div>
                  <div className="flex shrink-0 gap-2">
                    {task.state === "paused" && index === 0 && (
                      <button className={button} disabled={blocked} onClick={() => run(() => instructAgents(projectId, task.title, false))}>
                        Lanjutkan
                      </button>
                    )}
                    {task.tab && (
                      <button className={button} onClick={() => onShow(task.tab!)}>
                        Buka {TAB_NAMES[task.tab]}
                      </button>
                    )}
                  </div>
                </div>
                {task.steps.length > 0 && (
                  <details className="mt-1">
                    <summary className="cursor-pointer text-muted">{task.steps.length} langkah</summary>
                    <Steps steps={task.steps} />
                  </details>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

/** What was done, in order. The agent is named only where the work changes hands. */
function Steps({ steps, live = false }: { steps: AgentStep[]; live?: boolean }) {
  const box = useRef<HTMLOListElement>(null);
  useEffect(() => {
    if (live && box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [live, steps.length]);

  return (
    <ol ref={box} className="mt-3 max-h-80 space-y-1 overflow-y-auto text-sm" aria-live={live ? "polite" : undefined}>
      {steps.map((step, index) => (
        <li key={index} className="grid grid-cols-[4.5rem_9rem_1fr] gap-3">
          <time className="text-muted tabular-nums">
            {new Date(step.at * 1000).toLocaleTimeString("id-ID", { hour12: false })}
          </time>
          <span>{step.agent !== steps[index - 1]?.agent && AGENTS[step.agent].name}</span>
          <span className={`min-w-0 break-words ${live && index === steps.length - 1 ? "" : "text-muted"}`}>{step.text}</span>
        </li>
      ))}
    </ol>
  );
}

function Elapsed({ since }: { since: number }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  return <>{duration(Math.max(0, now / 1000 - since))}</>;
}

function duration(seconds: number): string {
  const whole = Math.round(seconds);
  return whole < 60 ? `${whole} detik` : `${Math.floor(whole / 60)} menit ${whole % 60} detik`;
}
