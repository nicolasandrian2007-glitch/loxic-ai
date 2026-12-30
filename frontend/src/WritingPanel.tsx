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
  type CloudChoice,
  type Writing,
} from "./api";
import DraftSources from "./DraftSources";
import DraftView from "./DraftView";
import { AiNotice, whereMade, button, field, PageHead, primaryButton, Problem, Working } from "./ui";

type Props = {
  projectId: number;
  cloud: CloudChoice | null;
  onOpen: (place: CitedPlace) => void;
  onShow: (tab: "dokumen" | "sumber" | "template") => void;
};

/** The Writing Agent: draft a chapter from the user's sources, and show what is not proven. */
export default function WritingPanel({ projectId, cloud, onOpen, onShow }: Props) {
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
    return error && <Problem>{error}</Problem>;
  }
  if (!writing.has_template) {
    return (
      <>
        <PageHead title="Tulis">Menyusun draf bab dari sumber yang Anda pilih.</PageHead>
        <div className="card flex items-center justify-between gap-4 p-4 text-sm">
          <p>Pilih template dahulu, supaya susunan babnya diketahui.</p>
          <button className={button} onClick={() => onShow("template")}>
            Buka Template
          </button>
        </div>
      </>
    );
  }
  if (writing.chapters.length === 0) {
    return (
      <PageHead title="Tulis">
        Tidak ada bab di template ini yang bisa ditulis dari sumber. Bab tentang metode, hasil, dan kesimpulan berisi
        data dan keputusan Anda sendiri.
      </PageHead>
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
    <section>
      <PageHead title="Tulis">
        Draf disusun {whereMade(cloud)}, hanya dari sumber yang Anda pilih. Kalimat yang belum terbukti ditandai. AI bisa
        salah paham, jadi baca sumbernya dan tulis ulang dengan kata-kata Anda sendiri.
      </PageHead>
      <AiNotice ai={writing.ai} model={writing.model} />

      <form onSubmit={submit} className="card grid gap-4 p-4 text-sm sm:grid-cols-2">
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
          <p className="self-end text-muted">
            Tetap Anda tulis sendiri karena berisi keputusan atau data Anda: {own.map((section) => section.title).join(", ")}.
          </p>
        )}
        <label className="block sm:col-start-1">
          Judul dokumen
          <input
            className={`${field} mt-1 block w-full`}
            value={document ?? writing.document}
            minLength={2}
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
        <div>
          <button className={primaryButton} disabled={blocked || !ready}>
            {draft ? "Susun ulang draf" : "Susun draf"}
          </button>
        </div>
      </form>

      {running && (
        <Working onStop={() => run(() => stopWriting(projectId))}>
          {writing.step || "Memulai"}…{writing.total > 1 && ` (${writing.done} dari ${writing.total})`}
        </Working>
      )}
      {(error ?? writing.error) && <Problem>{error ?? writing.error}</Problem>}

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
          numbering={writing.numbering}
          font={writing.font}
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
