import { useCallback, useEffect, useState } from "react";
import {
  applyTidy,
  CATEGORIES,
  changeTidyItem,
  discardTidy,
  errorMessage,
  getTidy,
  proposeTidy,
  stopTidy,
  undoTidy,
  type Category,
  type Folder,
  type TidyItem,
  type TidyPlan,
  type TidyStatus,
} from "./api";
import { button, field, primaryButton } from "./ui";

const RELEVANCE = { relevan: "Relevan", ragu: "Belum pasti", tidak_relevan: "Tidak relevan" } as const;
const dateFormat = new Intl.DateTimeFormat("id-ID", { dateStyle: "medium", timeStyle: "short" });
const nameOf = (path: string) => path.split("/").at(-1)!;

type Props = { projectId: number; folder: Folder; path: string; onMoved: () => void };

/** File Manager Agent: shows where files would go, moves the approved ones, and undoes moves. */
export default function TidyPanel({ projectId, folder, path, onMoved }: Props) {
  const [status, setStatus] = useState<TidyStatus | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(
    (signal?: AbortSignal) =>
      getTidy(projectId, signal)
        .then(setStatus)
        .catch((e) => signal?.aborted || setError(errorMessage(e))),
    [projectId],
  );
  useEffect(() => {
    const controller = new AbortController();
    refresh(controller.signal);
    return () => controller.abort();
  }, [refresh]);

  const running = status?.running ?? false;
  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => refresh(), 1000);
    return () => window.clearInterval(timer);
  }, [running, refresh]);

  async function run(action: () => Promise<unknown>, moved = false) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError(errorMessage(e));
    }
    await refresh();
    if (moved) onMoved();
    setBusy(false);
  }

  if (status === null) {
    return error && <p role="alert" className="mt-4 text-sm text-bad">{error}</p>;
  }

  const plans = status.plans.filter((plan) => plan.root === folder.path);
  const proposal = plans.find((plan) => plan.applied_at === null);
  const history = plans.filter((plan) => plan.items.some((item) => item.state === "moved" || item.state === "moving"));

  return (
    <div className="mt-4">
      <div className="flex items-center justify-between gap-4 text-sm">
        <p role="status" className="min-w-0 break-words text-muted">
          {running
            ? `Mempelajari ${Math.min(status.done + 1, status.total)} dari ${status.total}: ${status.current}`
            : "Usulkan tempat untuk dokumen di folder ini. File baru dipindahkan setelah Anda setujui."}
        </p>
        {running ? (
          <button className={button} onClick={() => run(() => stopTidy(projectId))}>
            Hentikan
          </button>
        ) : (
          <button
            className={button}
            disabled={busy || status.ai !== "ready"}
            onClick={() => run(() => proposeTidy(projectId, folder.id, path))}
          >
            Rapikan folder ini
          </button>
        )}
      </div>
      {status.ai === "no_model" && (
        <p className="mt-2 text-sm text-bad">
          Model AI untuk merapikan belum ada. Jalankan di terminal: <code>ollama pull {status.model}</code>
        </p>
      )}
      {(error ?? status.error) && (
        <p role="alert" className="mt-3 text-sm text-bad">
          {error ?? status.error}
        </p>
      )}

      {proposal && !running && (
        <Proposal
          key={proposal.id}
          plan={proposal}
          busy={busy}
          onChange={(item, category, topic) =>
            run(() => changeTidyItem(projectId, proposal.id, item.id, category, topic))
          }
          onDiscard={() => run(() => discardTidy(projectId, proposal.id))}
          onApply={(moves) => run(() => applyTidy(projectId, proposal.id, moves), true)}
        />
      )}

      {plans
        .filter((plan) => plan.applied_at !== null)
        .slice(0, 1)
        .flatMap((plan) => plan.items.filter((item) => item.error))
        .map((item) => (
          <p key={item.id} className="mt-3 text-sm break-words text-bad">
            {nameOf(item.source)}: {item.error}
          </p>
        ))}

      {history.length > 0 && (
        <details className="mt-3 text-sm">
          <summary className="cursor-pointer text-muted">Riwayat pemindahan</summary>
          {history.map((plan) => (
            <div key={plan.id} className="mt-3 border-t border-line pt-3">
              <div className="flex items-center justify-between gap-4">
                <span>{dateFormat.format(new Date(plan.applied_at!))}</span>
                <button
                  className={button}
                  disabled={busy || running}
                  onClick={() => run(() => undoTidy(projectId, plan.id, null), true)}
                >
                  Kembalikan semua
                </button>
              </div>
              <ul className="mt-2 divide-y divide-line">
                {plan.items
                  .filter((item) => item.state === "moved" || item.state === "moving")
                  .map((item) => (
                    <li key={item.id} className="flex items-center justify-between gap-4 py-2">
                      <span className="min-w-0 break-words">
                        {item.source} <span className="text-muted">ke {item.target}</span>
                      </span>
                      <button
                        className="cursor-pointer text-muted hover:text-text"
                        aria-label={`Kembalikan ${nameOf(item.source)}`}
                        disabled={busy || running}
                        onClick={() => run(() => undoTidy(projectId, plan.id, item.id), true)}
                      >
                        Kembalikan
                      </button>
                    </li>
                  ))}
              </ul>
            </div>
          ))}
        </details>
      )}
    </div>
  );
}

type ProposalProps = {
  plan: TidyPlan;
  busy: boolean;
  onChange: (item: TidyItem, category: Category, topic: string) => void;
  onDiscard: () => void;
  onApply: (moves: Record<number, string>) => void;
};

function Proposal({ plan, busy, onChange, onDiscard, onApply }: ProposalProps) {
  // Uncertain ones start unchecked: the user should look at those first.
  const [checked, setChecked] = useState(
    () => new Set(plan.items.filter((item) => item.relevance !== "ragu").map((item) => item.id)),
  );
  const toggle = (id: number) => {
    const next = new Set(checked);
    if (!next.delete(id)) next.add(id);
    setChecked(next);
  };
  const approved = plan.items.filter((item) => checked.has(item.id));

  return (
    <div className="mt-4 rounded-lg border border-line">
      <h3 className="px-4 pt-4 font-medium">Usulan untuk {plan.base || "folder ini"}</h3>
      <ul className="mt-2 divide-y divide-line">
        {plan.items.map((item) => (
          <li key={item.id} className="flex gap-3 px-4 py-3 text-sm">
            <input
              type="checkbox"
              className="mt-1"
              aria-label={`Pindahkan ${nameOf(item.source)}`}
              checked={checked.has(item.id)}
              onChange={() => toggle(item.id)}
            />
            <div className="min-w-0 flex-1">
              <p className="font-medium break-words">{nameOf(item.source)}</p>
              <p className="mt-0.5 break-words text-muted">
                {RELEVANCE[item.relevance]}. {item.reason}
              </p>
              <div className="mt-2 flex flex-wrap gap-2">
                <select
                  className={field}
                  aria-label={`Jenis ${nameOf(item.source)}`}
                  value={item.category}
                  disabled={busy}
                  onChange={(event) => onChange(item, event.target.value as Category, item.topic)}
                >
                  {Object.entries(CATEGORIES).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
                <input
                  key={item.topic}
                  className={field}
                  aria-label={`Topik ${nameOf(item.source)}`}
                  placeholder="Tanpa topik"
                  defaultValue={item.topic}
                  maxLength={40}
                  onKeyDown={(event) => event.key === "Enter" && event.currentTarget.blur()}
                  onBlur={(event) =>
                    event.target.value !== item.topic && onChange(item, item.category, event.target.value)
                  }
                />
              </div>
              <p className="mt-2 break-words text-muted">Dipindahkan ke {item.target}</p>
            </div>
          </li>
        ))}
      </ul>
      <div className="flex justify-end gap-3 border-t border-line p-4">
        <button className={button} disabled={busy} onClick={onDiscard}>
          Buang usulan
        </button>
        <button
          className={primaryButton}
          disabled={busy || approved.length === 0}
          onClick={() => onApply(Object.fromEntries(approved.map((item) => [item.id, item.target])))}
        >
          Pindahkan {approved.length} file
        </button>
      </div>
    </div>
  );
}
