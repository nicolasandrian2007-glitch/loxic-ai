import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import {
  askChat,
  clearChat,
  errorMessage,
  getChat,
  prepareChat,
  stopChat,
  type Chat,
  type ChatMessage,
  type ChatSource,
  type CloudChoice,
  type Folder,
} from "./api";
import { AiNotice, whereMade, button, field, PageHead, placeOf, primaryButton, Problem, quietButton, Working } from "./ui";

const PROBLEMS = {
  quote: "Perlu dicek: kutipannya tidak ditemukan di sumber ini.",
  number: "Perlu dicek: ada angka yang tidak ditemukan di sumber ini.",
  support: "Perlu dicek: sumber ini mungkin tidak mendukung pernyataan di atas.",
} as const;

type Props = {
  projectId: number;
  folders: Folder[];
  moves: number;
  cloud: CloudChoice | null;
  onOpen: (source: ChatSource) => void;
  onShowDocuments: () => void;
};

/** Ask the Manager Agent about the project's documents. */
export default function ChatPanel({ projectId, folders, moves, cloud, onOpen, onShowDocuments }: Props) {
  const [chat, setChat] = useState<Chat | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const end = useRef<HTMLDivElement>(null);

  const refresh = useCallback(
    (signal?: AbortSignal) =>
      getChat(projectId, signal)
        .then(setChat)
        .catch((e) => signal?.aborted || setError(errorMessage(e))),
    [projectId],
  );
  // Revoking a folder or moving files changes which sources can be opened, and where they are.
  useEffect(() => {
    const controller = new AbortController();
    refresh(controller.signal);
    return () => controller.abort();
  }, [refresh, folders, moves]);

  const running = chat?.running ?? false;
  const ready = chat?.ai === "ready";
  useEffect(() => {
    if (chat === null || (!running && ready)) return;
    const timer = window.setInterval(() => refresh(), running ? 700 : 4000);
    return () => window.clearInterval(timer);
  }, [chat === null, running, ready, refresh]);

  useEffect(() => {
    // Only saves time; if it fails, asking a question shows why.
    prepareChat(projectId).catch(() => {});
  }, [projectId]);

  const count = chat?.messages.length ?? 0;
  useEffect(() => {
    if (count > 0) end.current?.scrollIntoView({ block: "nearest" });
  }, [count, running]);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError(errorMessage(e));
    }
    await refresh();
    setBusy(false);
  }

  const submit = (event: FormEvent) => {
    event.preventDefault();
    run(async () => {
      await askChat(projectId, text);
      setText("");
    });
  };

  const clear = () => {
    if (window.confirm("Hapus percakapan ini?\n\nDokumen Anda tidak akan berubah.")) run(() => clearChat(projectId));
  };

  if (chat === null) {
    return error && <Problem>{error}</Problem>;
  }

  return (
    <section>
      <PageHead
        title="Tanya"
        action={
          count > 0 && (
            <button className={quietButton} onClick={clear} disabled={busy || running}>
              Hapus percakapan
            </button>
          )
        }
      >
        Jawaban hanya diambil dari dokumen di proyek ini dan disusun {whereMade(cloud)}. AI bisa salah paham, jadi buka
        sumbernya sebelum Anda mengutip.
      </PageHead>

      <AiNotice ai={chat.ai} model={chat.model} />
      {chat.files === 0 && (
        <div className="card mt-4 flex items-center justify-between gap-4 p-4 text-sm">
          <p>Belum ada dokumen yang dibaca, jadi belum ada yang bisa ditanyakan.</p>
          <button className={button} onClick={onShowDocuments}>
            Buka Dokumen
          </button>
        </div>
      )}

      <ol className="mt-6 space-y-8" aria-live="polite">
        {chat.messages.map((message) => (
          <li key={message.id}>
            <Message message={message} onOpen={onOpen} />
          </li>
        ))}
      </ol>
      {running && (
        <Working onStop={() => run(() => stopChat(projectId))}>{chat.step || "Memulai"}…</Working>
      )}
      {(error ?? chat.error) && <Problem>{error ?? chat.error}</Problem>}

      <form onSubmit={submit} className="sticky bottom-0 mt-6 flex gap-3 bg-page py-4">
        <input
          className={`${field} min-w-0 flex-1`}
          aria-label="Pertanyaan Anda"
          placeholder="Contoh: berapa galat sensor pH di penelitian terdahulu?"
          value={text}
          minLength={2}
          maxLength={1000}
          required
          onChange={(event) => setText(event.target.value)}
        />
        <button className={primaryButton} disabled={busy || running || !ready}>
          Kirim
        </button>
      </form>
      <div ref={end} />
    </section>
  );
}

function Message({ message, onOpen }: { message: ChatMessage; onOpen: (source: ChatSource) => void }) {
  if (message.role === "user") {
    return <p className="ml-auto w-fit max-w-[85%] rounded-xl bg-raised px-4 py-3 break-words whitespace-pre-line">{message.text}</p>;
  }
  if (message.kind !== "answer") {
    return (
      <p className={`max-w-[70ch] leading-6 break-words whitespace-pre-line ${message.kind === "error" ? "text-bad" : ""}`}>
        {message.text}
      </p>
    );
  }
  return (
    <div>
      {message.text && <p className="mb-3 text-sm text-muted">{message.text}</p>}
      <ul className="space-y-3">
        {message.statements.map((statement, index) => {
          const source = message.sources.find((candidate) => candidate.number === statement.source)!;
          return (
            <li key={index}>
              <p className="max-w-[70ch] leading-6 break-words">
                {statement.text}{" "}
                <button
                  className="cursor-pointer text-sm text-muted hover:text-text disabled:cursor-default"
                  aria-label={`Buka sumber ${source.number}: ${source.path}`}
                  disabled={!source.available}
                  onClick={() => onOpen(source)}
                >
                  [{source.number}]
                </button>
              </p>
              {statement.problem && <p className="mt-1 text-sm text-bad">{PROBLEMS[statement.problem]}</p>}
              {statement.problem !== "quote" && (
                <details className="mt-1 text-sm text-muted" open={statement.problem !== null}>
                  <summary className="cursor-pointer">Kutipan asli</summary>
                  <blockquote className="mt-2 ml-7 break-words whitespace-pre-line">
                    <span className="marked">{statement.quote}</span>
                  </blockquote>
                </details>
              )}
            </li>
          );
        })}
      </ul>
      <ol className="mt-4 space-y-1 border-t border-line pt-3 text-sm">
        {message.sources.map((source) => (
          <li key={source.number} className="break-words">
            [{source.number}]{" "}
            {source.available ? (
              <button className="link text-left break-all" onClick={() => onOpen(source)}>
                {source.path}
              </button>
            ) : (
              source.path
            )}
            <span className="text-muted">
              , {placeOf(source)}
              {!source.available && " (akses folder sudah dicabut)"}
            </span>
          </li>
        ))}
      </ol>
    </div>
  );
}
