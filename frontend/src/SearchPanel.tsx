import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  errorMessage,
  getIndex,
  searchDocuments,
  startIndex,
  stopIndex,
  type Folder,
  type IndexStatus,
  type SearchResult,
} from "./api";
import { AiNotice, button, field, placeOf, primaryButton, Problem } from "./ui";

type Props = { projectId: number; folders: Folder[]; moves: number; shown: boolean; onOpen: (result: SearchResult) => void };

/** Read documents into the search index, and search them by meaning. */
export default function SearchPanel({ projectId, folders, moves, shown, onOpen }: Props) {
  const [index, setIndex] = useState<IndexStatus | null>(null);
  const [question, setQuestion] = useState("");
  const [results, setResults] = useState<SearchResult[] | null>(null);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(
    (signal?: AbortSignal) =>
      getIndex(projectId, signal)
        .then(setIndex)
        .catch((e) => signal?.aborted || setError(errorMessage(e))),
    [projectId],
  );

  // Adding or revoking a folder, or moving files, changes what is indexed, and makes old results wrong.
  useEffect(() => {
    const controller = new AbortController();
    setResults(null);
    refresh(controller.signal);
    return () => controller.abort();
  }, [refresh, folders, moves]);

  // Another agent may have read documents while a different tab was open.
  useEffect(() => {
    if (shown) refresh();
  }, [shown, refresh]);

  const running = index?.running ?? false;
  const ready = index?.ai === "ready";
  useEffect(() => {
    if (index === null || (!running && ready)) return;
    // Also polls while the AI is missing, so starting Ollama is noticed without a reload.
    const timer = window.setInterval(() => refresh(), running ? 1000 : 4000);
    return () => window.clearInterval(timer);
  }, [index === null, running, ready, refresh]);

  async function change(action: (id: number) => Promise<void>) {
    setError(null);
    try {
      await action(projectId);
    } catch (e) {
      setError(errorMessage(e));
    }
    await refresh();
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setSearching(true);
    setError(null);
    try {
      setResults(await searchDocuments(projectId, question));
    } catch (e) {
      setResults(null);
      setError(errorMessage(e));
    } finally {
      setSearching(false);
    }
  }

  if (index === null) {
    return error && <Problem>{error}</Problem>;
  }

  return (
    <section className="mt-10">
      <h2 className="font-medium">Cari di dokumen</h2>
      <AiNotice ai={index.ai} model="qwen3-embedding:0.6b" />

      <div className="mt-3 flex items-center justify-between gap-4 text-sm">
        <p role="status" className="min-w-0 break-words text-muted">
          {running
            ? index.total === 0
              ? "Memeriksa folder…"
              : `Membaca ${Math.min(index.done + 1, index.total)} dari ${index.total}: ${index.current}`
            : index.files === 0
              ? "Dokumen perlu dibaca sekali sebelum bisa dicari. Semuanya diproses di komputer ini."
              : `${index.files} dokumen sudah dibaca.`}
        </p>
        {running ? (
          <button className={button} onClick={() => change(stopIndex)}>
            Hentikan
          </button>
        ) : (
          <button className={button} disabled={!ready} onClick={() => change(startIndex)}>
            {index.files === 0 ? "Baca dokumen" : "Baca yang baru"}
          </button>
        )}
      </div>

      {index.notes.length > 0 && (
        <details className="mt-3 text-sm">
          <summary className="text-muted">{index.notes.length} dokumen perlu diperhatikan</summary>
          <ul className="mt-2 space-y-2 pl-6">
            {index.notes.map(({ path, note }) => (
              <li key={path} className="break-words">
                {path}: <span className="text-muted">{note}</span>
              </li>
            ))}
          </ul>
        </details>
      )}

      <form onSubmit={submit} className="mt-4 flex gap-3">
        <input
          className={`${field} min-w-0 flex-1`}
          aria-label="Yang ingin dicari"
          placeholder="Contoh: pengaruh suhu terhadap kadar oksigen"
          value={question}
          minLength={2}
          maxLength={500}
          required
          onChange={(event) => setQuestion(event.target.value)}
        />
        <button className={primaryButton} disabled={searching || !ready || index.files === 0}>
          {searching ? "Mencari…" : "Cari"}
        </button>
      </form>
      {(error ?? index.error) && <Problem>{error ?? index.error}</Problem>}

      {results?.length === 0 && (
        <p className="mt-4 text-sm text-muted">Tidak ditemukan bagian yang cocok di dokumen Anda.</p>
      )}
      {results && results.length > 0 && (
        <>
          <p className="mt-4 text-sm text-muted">Bagian yang paling mendekati, mulai dari yang terdekat:</p>
          <ol className="mt-2 rows">
            {results.map((result, number) => (
              <li key={number}>
                <button
                  className="link text-left text-sm font-medium break-all"
                  onClick={() => onOpen(result)}
                >
                  {result.path}
                </button>
                <p className="mt-1 text-sm text-muted">
                  {placeOf(result)}
                  {result.changed && " · file berubah sejak dibaca"}
                </p>
                <p className="mt-2 line-clamp-4 text-sm leading-6 break-words">{result.text}</p>
              </li>
            ))}
          </ol>
        </>
      )}
    </section>
  );
}
