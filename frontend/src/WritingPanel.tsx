import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  deleteDraft,
  errorMessage,
  getWriting,
  MODES,
  readSourceDetails,
  stopWriting,
  writeDraft,
  type CitedPlace,
  type Writing,
} from "./api";
import DraftSources from "./DraftSources";
import DraftView from "./DraftView";
import { button, field, primaryButton } from "./ui";

type Props = {
  projectId: number;
  onOpen: (place: CitedPlace) => void;
  onShow: (tab: "dokumen" | "sumber" | "template") => void;
};

/** The Writing Agent: draft a chapter from the user's sources, and show what is not proven. */
export default function WritingPanel({ projectId, onOpen, onShow }: Props) {
  const [writing, setWriting] = useState<Writing | null>(null);
  const [chosen, setChosen] = useState<number | null>(null);
  const [document, setDocument] = useState<string | null>(null);
  const [wish, setWish] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(
    (signal?: AbortSignal) =>
      getWriting(projectId, signal)
        .then(setWriting)
        .catch((e) => signal?.aborted || setError(errorMessage(e))),
    [projectId],
  );
  useEffect(() => {
    const controller = new AbortController();
    refresh(controller.signal);
    return () => controller.abort();
  }, [refresh]);

  const running = writing?.running ?? false;
  const ready = writing?.ai === "ready";
  useEffect(() => {
    if (writing === null || (!running && ready)) return;
    const timer = window.setInterval(() => refresh(), running ? 1000 : 4000);
    return () => window.clearInterval(timer);
  }, [writing === null, running, ready, refresh]);

  /** Gives true if the action worked. */
  async function run(action: () => Promise<unknown>): Promise<boolean> {
    setBusy(true);
    setError(null);
    let worked = true;
    try {
      await action();
    } catch (e) {
      setError(errorMessage(e));
      worked = false;
    }
    await refresh();
    setBusy(false);
    return worked;
  }

  if (writing === null) {
    return error && <p role="alert" className="mt-8 text-sm text-bad">{error}</p>;
  }
  if (!writing.has_template) {
    return (
      <div className="mt-8 flex items-center justify-between gap-4 text-sm">
        <p>Pilih template dahulu, supaya susunan babnya diketahui.</p>
        <button className={button} onClick={() => onShow("template")}>
          Buka Template
        </button>
      </div>
    );
  }
  if (writing.chapters.length === 0) {
    return (
      <p className="mt-8 text-sm">
        Tidak ada bab di template ini yang bisa ditulis dari sumber. Bab tentang metode, hasil, dan kesimpulan berisi
        data dan keputusan Anda sendiri.
      </p>
    );
  }

  const chapter =
    writing.chapters.find((candidate) => candidate.position === chosen) ??
    writing.chapters.find((candidate) => candidate.title === "Tinjauan Pustaka") ??
    writing.chapters[0];
  const draft = writing.drafts.find((candidate) => candidate.id === chapter.draft_id);
  const own = chapter.sections.filter((section) => section.own);
  const blocked = busy || running;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (draft && !window.confirm(`Susun ulang ${chapter.title}?\n\nDraf yang sekarang, termasuk perubahan Anda, akan diganti.`))
      return;
    run(() => writeDraft(projectId, chapter.position, document ?? writing.document, wish));
  };

  return (
    <section className="mt-8">
      <h2 className="font-medium">Susun draf bab</h2>
      <p className="mt-1 text-sm text-muted">
        Draf disusun di komputer ini, hanya dari sumber yang Anda pilih. Kalimat yang belum terbukti ditandai. AI bisa
        salah paham, jadi baca sumbernya dan tulis ulang dengan kata-kata Anda sendiri.
      </p>
      {writing.ai === "no_ollama" && (
        <p className="mt-3 text-sm text-bad">Ollama belum berjalan. Buka Ollama dari menu Start.</p>
      )}
      {writing.ai === "no_model" && (
        <p className="mt-3 text-sm text-bad">
          Model AI belum ada. Jalankan di terminal: <code>ollama pull {writing.model}</code>
        </p>
      )}

      <form onSubmit={submit} className="mt-4 space-y-4 text-sm">
        <label className="block">
          Bab
          <select
            className={`${field} mt-1 block w-full`}
            value={chapter.position}
            onChange={(event) => setChosen(Number(event.target.value))}
          >
            {writing.chapters.map((option) => (
              <option key={option.position} value={option.position}>
                {option.number === null ? "" : `${option.number}. `}
                {option.title}
                {option.draft_id === null ? "" : " (sudah ada draf)"}
              </option>
            ))}
          </select>
        </label>
        {own.length > 0 && (
          <p className="text-muted">
            Tetap Anda tulis sendiri karena berisi keputusan atau data Anda: {own.map((section) => section.title).join(", ")}.
          </p>
        )}
        <label className="block">
          Judul dokumen
          <input
            className={`${field} mt-1 block w-full`}
            value={document ?? writing.document}
            minLength={5}
            maxLength={300}
            required
            onChange={(event) => setDocument(event.target.value)}
          />
          <span className="mt-1 block text-muted">
            Makin lengkap judulnya, makin tepat sumber yang dicari.
          </span>
        </label>
        <label className="block">
          Arahan (boleh kosong)
          <input
            className={`${field} mt-1 block w-full`}
            placeholder="Contoh: tekankan sensor pH dan kekeruhan"
            value={wish}
            maxLength={500}
            onChange={(event) => setWish(event.target.value)}
          />
        </label>
        <button className={primaryButton} disabled={blocked || !ready}>
          {draft ? "Susun ulang draf" : "Susun draf"}
        </button>
      </form>

      {running && (
        <div className="mt-6 flex items-center justify-between gap-4 text-sm">
          <p role="status" className="min-w-0 break-words text-muted">
            {writing.step || "Memulai"}…{writing.total > 1 && ` (${writing.done} dari ${writing.total})`}
          </p>
          <button className={button} onClick={() => run(() => stopWriting(projectId))}>
            Hentikan
          </button>
        </div>
      )}
      {(error ?? writing.error) && (
        <p role="alert" className="mt-4 text-sm text-bad">
          {error ?? writing.error}
        </p>
      )}

      <DraftSources
        projectId={projectId}
        writing={writing}
        disabled={blocked}
        onRun={run}
        onRead={() => run(() => readSourceDetails(projectId))}
        onShow={onShow}
      />

      {draft && (
        <DraftView
          key={draft.id}
          projectId={projectId}
          draft={draft}
          disabled={blocked}
          ready={ready}
          modeName={MODES[draft.mode].name}
          onRun={run}
          onOpen={onOpen}
          onDelete={() => {
            if (window.confirm("Hapus draf ini?\n\nDokumen dan sumber Anda tidak akan berubah.")) run(() => deleteDraft(projectId, draft.id));
          }}
        />
      )}
    </section>
  );
}
