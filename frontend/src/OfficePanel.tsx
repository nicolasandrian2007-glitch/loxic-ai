import { useEffect, useRef, useState, type FormEvent } from "react";
import { FolderOpen, Library, ListTree, PenLine, UsersRound } from "lucide-react";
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
import { button, field, PageHead, primaryButton, Problem, quietButton } from "./ui";

const TAB_NAMES: Record<Tab, string> = {
  dokumen: "Dokumen",
  tanya: "Tanya",
  sumber: "Sumber",
  template: "Template",
  tulis: "Tulis",
};
const STATES = { working: "Bekerja", waiting: "Menunggu Anda", idle: "Siap" } as const;
const TONES = { working: "text-ok", waiting: "text-bad", idle: "text-muted" } as const;
const ICONS = { manager: UsersRound, file_manager: FolderOpen, template: ListTree, research: Library, writing: PenLine } as const;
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
    return lost && <Problem>Sambungan langsung ke agen terputus. Mencoba lagi…</Problem>;
  }
  const { running, waiting, history } = office;
  const blocked = busy || running !== null || office.elsewhere;

  return (
    <section>
      <PageHead title="Agent Office">
        Tulis satu tugas. Academic Manager membaginya ke agen lain, dan yang perlu persetujuan Anda selalu ditanyakan
        dahulu.
      </PageHead>
      <form onSubmit={submit} className="flex gap-3">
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
            <button key={example} type="button" className={`${button} font-normal text-soft`} onClick={() => setText(example)}>
              {example}
            </button>
          ))}
        </div>
      )}
      {office.elsewhere && (
        <p className="mt-3 text-sm text-muted">Para agen sedang bekerja di proyek lain. Tunggu sampai selesai.</p>
      )}
      {(error || lost) && <Problem>{error ?? "Sambungan langsung ke agen terputus. Mencoba lagi…"}</Problem>}

      <h2 className="mt-10">Para agen</h2>
      <ul data-agents className="rows mt-3 text-sm">
        {office.agents.map((agent) => {
          const Icon = ICONS[agent.key];
          return (
            <li key={agent.key} className="grid grid-cols-[16px_1fr_auto] gap-x-3 sm:grid-cols-[16px_152px_1fr_auto]">
              <Icon aria-hidden="true" className={`h-5 w-4 ${TONES[agent.state]}`} strokeWidth={1.5} />
              <h3>{AGENTS[agent.key].name}</h3>
              <p className="order-last col-span-2 col-start-2 mt-1 min-w-0 break-words sm:order-none sm:col-span-1 sm:col-start-auto sm:mt-0">
                {agent.state === "working" ? (
                  <span className="marked">{agent.text}…</span>
                ) : agent.state === "waiting" ? (
                  agent.text
                ) : (
                  <span className="text-muted">{AGENTS[agent.key].job}</span>
                )}
              </p>
              <span className={TONES[agent.state]}>{STATES[agent.state]}</span>
            </li>
          );
        })}
      </ul>

      {running && (
        <div className="mt-10">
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
          <div className="card mt-3 px-4 pb-4">
            <Steps steps={running.steps} live />
          </div>
        </div>
      )}

      {waiting.length > 0 && (
        <div className="mt-10">
          <h2 className="font-medium">Menunggu Anda</h2>
          <ul className="rows mt-3 text-sm">
            {waiting.map((item) => (
              <li key={item.text} className="flex items-center justify-between gap-4">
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
        <div className="mt-10">
          <div className="flex items-center justify-between gap-4">
            <h2 className="font-medium">Riwayat tugas</h2>
            <button
              className={quietButton}
              disabled={busy}
              onClick={() => {
                if (window.confirm("Hapus riwayat tugas?\n\nHasil pekerjaan para agen tidak ikut terhapus.")) run(() => forgetTasks(projectId));
              }}
            >
              Hapus riwayat
            </button>
          </div>
          <ul className="rows mt-3 text-sm">
            {history.map((task, index) => (
              <li key={task.id}>
                <div className="flex items-start justify-between gap-4">
                  <div className="min-w-0">
                    <p className="font-medium break-words">{task.title}</p>
                    <p className={`mt-1 break-words ${task.state === "failed" ? "text-bad" : "text-muted"}`}>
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
                    <summary className="text-muted">{task.steps.length} langkah</summary>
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
        <li key={index} className="grid grid-cols-[64px_1fr] gap-x-3 sm:grid-cols-[64px_144px_1fr]">
          <time className="text-muted tabular-nums">
            {new Date(step.at * 1000).toLocaleTimeString("id-ID", { hour12: false })}
          </time>
          <span className="max-sm:col-start-2 max-sm:row-start-1 empty:hidden sm:empty:block">{step.agent !== steps[index - 1]?.agent && AGENTS[step.agent].name}</span>
          <span className="min-w-0 break-words text-soft max-sm:col-start-2">
            {live && index === steps.length - 1 ? <span className="marked">{step.text}</span> : step.text}
          </span>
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
