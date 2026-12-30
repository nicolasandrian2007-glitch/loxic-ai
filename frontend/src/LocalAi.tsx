import { useEffect, useState } from "react";
import { downloadModels, errorMessage, stopDownload, type AiOverview } from "./api";
import { button, primaryButton, Problem, quietButton } from "./ui";

const size = new Intl.NumberFormat("id-ID", { maximumFractionDigits: 1 });
const gigabytes = (bytes: number) => `${size.format(bytes / 1e9)} GB`;

/** Whether the AI on this computer is ready, and what is still needed to get it ready. */
export default function LocalAi({ overview, onChanged }: { overview: AiOverview; onChanged: () => Promise<unknown> }) {
  const [error, setError] = useState<string | null>(null);
  const { local, local_models, missing, download } = overview;
  const waiting = download.running || local === "no_ollama";

  // Also notices by itself when the user has just installed Ollama.
  useEffect(() => {
    if (!waiting) return;
    const timer = setInterval(onChanged, download.running ? 1000 : 4000);
    return () => clearInterval(timer);
  }, [waiting, download.running, onChanged]);

  const run = (action: () => Promise<void>) => {
    setError(null);
    action()
      .then(onChanged)
      .catch((e) => setError(errorMessage(e)));
  };

  return (
    <div className="card mt-3 p-4 text-sm">
      <p>
        {local_models.join(" dan ")} <span className="text-muted">lewat Ollama, gratis dan tanpa internet</span>
      </p>
      {local === "ready" && <p className="mt-1 text-ok">Siap dipakai</p>}
      {local === "no_ollama" && (
        <>
          <p className="mt-2 max-w-[70ch]">
            LOXIC.AI memakai Ollama, program gratis yang menjalankan AI di komputer Anda. Pasang dan buka Ollama; halaman
            ini akan mengenalinya sendiri. Jika sudah terpasang, buka dari menu Start.
          </p>
          <a className={`${button} mt-3`} href="https://ollama.com/download" target="_blank" rel="noopener noreferrer">
            Buka situs Ollama
          </a>
        </>
      )}
      {local === "no_model" && !download.running && (
        <>
          <p className="mt-2 max-w-[70ch]">
            {missing.length === local_models.length
              ? "Model AI-nya belum ada. Unduhan ini sekitar 4 GB dan hanya perlu sekali."
              : `Yang belum ada: ${missing.join(", ")}.`}
          </p>
          <button className={`${primaryButton} mt-3`} onClick={() => run(downloadModels)}>
            Unduh model AI
          </button>
        </>
      )}
      {download.running && (
        <div className="mt-3">
          <p role="status">
            Mengunduh {download.model}
            {download.total > 0 && (
              <span className="text-muted tabular-nums">
                , {gigabytes(download.done)} dari {gigabytes(download.total)}
              </span>
            )}
          </p>
          <div className="mt-2 flex items-center gap-4">
            <progress
              className="h-1.5 w-full appearance-none overflow-hidden rounded-full [&::-webkit-progress-bar]:bg-line [&::-webkit-progress-value]:bg-ok"
              aria-label={`Unduhan ${download.model}`}
              value={download.total ? download.done : undefined}
              max={download.total || undefined}
            />
            <button className={quietButton} onClick={() => run(stopDownload)}>
              Hentikan
            </button>
          </div>
        </div>
      )}
      {(error ?? download.error) && <Problem>{error ?? download.error}</Problem>}
    </div>
  );
}
