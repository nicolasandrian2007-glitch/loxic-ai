import { useCallback, useEffect, useState, type FormEvent } from "react";
import { AI_SERVICES, deleteKey, errorMessage, getAiOverview, saveKey, type AiOverview, type AiService } from "./api";
import { AiNotice, button, field, PageHead, Problem, quietButton } from "./ui";

const count = new Intl.NumberFormat("id-ID");
const money = new Intl.NumberFormat("id-ID", { style: "currency", currency: "USD", maximumFractionDigits: 4 });

/** Keys for online AI services, and what was used. Each project still decides for itself. */
export default function AiPage() {
  const [overview, setOverview] = useState<AiOverview | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(
    (signal?: AbortSignal) =>
      getAiOverview(signal)
        .then(setOverview)
        .catch((e) => signal?.aborted || setError(errorMessage(e))),
    [],
  );
  useEffect(() => {
    const controller = new AbortController();
    refresh(controller.signal);
    return () => controller.abort();
  }, [refresh]);

  if (overview === null) return error && <Problem>{error}</Problem>;

  return (
    <>
      <PageHead title="Model AI">
        LOXIC.AI memakai AI di komputer ini. AI online hanya tambahan, dan baru dipakai di proyek yang Anda izinkan.
      </PageHead>

      <h2>Di komputer ini</h2>
      <div className="card mt-3 px-4 py-3 text-sm">
        <p>
          {overview.local_model} <span className="text-muted">lewat Ollama, gratis dan tanpa internet</span>
        </p>
        {overview.local === "ready" ? (
          <p className="mt-1 text-ok">Siap dipakai</p>
        ) : (
          <AiNotice ai={overview.local} model={overview.local_model} />
        )}
      </div>

      <h2 className="mt-10">AI online</h2>
      <p className="mt-1 max-w-[70ch] text-sm text-muted">
        Buat akun di salah satu layanan, salin kunci API-nya, lalu tempel di sini. Kunci dienkripsi oleh Windows dan hanya
        dikirim ke layanan itu sendiri. Groq dan Gemini mensyaratkan usia minimal 18 tahun. Batas gratis diperiksa pada 30
        Desember 2026 dan bisa berubah.
      </p>
      <ul className="rows mt-3 text-sm">
        {(Object.keys(AI_SERVICES) as AiService[]).map((service) => (
          <li key={service} className="py-4!">
            <h3>{AI_SERVICES[service].name}</h3>
            <p className="mt-1 max-w-[75ch] text-soft">{AI_SERVICES[service].free}</p>
            <p className={`mt-1 max-w-[75ch] ${AI_SERVICES[service].trains ? "text-bad" : "text-muted"}`}>
              {AI_SERVICES[service].privacy}
            </p>
            <KeyForm
              service={service}
              name={AI_SERVICES[service].name}
              site={AI_SERVICES[service].site}
              ending={overview.keys[service]}
              onChanged={refresh}
            />
          </li>
        ))}
      </ul>

      <h2 className="mt-10">Pencarian jurnal</h2>
      <div className="card mt-3 p-4 text-sm">
        <h3>OpenAlex</h3>
        <p className="mt-1 max-w-[75ch] text-soft">
          Tanpa kunci, sekitar 100 pencarian per hari. Kunci gratis menaikkannya menjadi sekitar 1.000. Yang dikirim tetap
          hanya kata kunci.
        </p>
        <KeyForm
          service="openalex"
          name="OpenAlex"
          site="https://openalex.org/settings/api"
          ending={overview.keys.openalex}
          onChanged={refresh}
        />
      </div>

      <h2 className="mt-10">Pemakaian bulan ini</h2>
      {overview.usage.length === 0 ? (
        <p className="mt-2 text-sm text-muted">Belum ada yang dikirim ke AI online.</p>
      ) : (
        <>
          <div className="card mt-3 overflow-x-auto px-4">
            <table className="w-full text-left text-sm tabular-nums">
              <thead className="text-muted">
                <tr className="border-b border-line">
                  <th className="py-2 font-normal">Model</th>
                  <th className="py-2 pl-4 text-right font-normal">Hari ini</th>
                  <th className="py-2 pl-4 text-right font-normal">Permintaan</th>
                  <th className="py-2 pl-4 text-right font-normal">Token</th>
                  <th className="py-2 pl-4 text-right font-normal">Biaya</th>
                </tr>
              </thead>
              <tbody>
                {overview.usage.map((row) => (
                  <tr key={row.service + row.model} className="border-b border-line last:border-0">
                    <td className="py-2 break-all">
                      {row.model} <span className="text-muted">{AI_SERVICES[row.service].name}</span>
                    </td>
                    <td className="py-2 pl-4 text-right">{count.format(row.today)}</td>
                    <td className="py-2 pl-4 text-right">{count.format(row.requests)}</td>
                    <td className="py-2 pl-4 text-right">{count.format(row.tokens_in + row.tokens_out)}</td>
                    <td className="py-2 pl-4 text-right">{row.cost === null ? "tidak diketahui" : money.format(row.cost)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-3 max-w-[75ch] text-sm text-muted">
            Untuk Groq dan Gemini, ini perkiraan seandainya akun Anda berbayar. Pada paket gratis Anda tidak membayar apa pun.
            Untuk OpenRouter, ini biaya yang dilaporkannya.
          </p>
        </>
      )}
    </>
  );
}

type KeyProps = {
  service: AiService | "openalex";
  name: string;
  site: string;
  ending: string | undefined;
  onChanged: () => Promise<unknown>;
};

function KeyForm({ service, name, site, ending, onChanged }: KeyProps) {
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      setKey("");
      await onChanged();
    } catch (e) {
      setError(errorMessage(e));
    }
    setBusy(false);
  }
  const submit = (event: FormEvent) => {
    event.preventDefault();
    run(() => saveKey(service, key));
  };
  const remove = () => {
    const effect = service === "openalex" ? "" : "\n\nProyek yang memakainya kembali ke AI di komputer ini.";
    if (window.confirm(`Hapus kunci ${name}?${effect}`)) run(() => deleteKey(service));
  };

  return (
    <>
      {ending ? (
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <p>
            <span className="text-ok">Kunci tersimpan</span> <span className="text-muted">berakhiran {ending}</span>
          </p>
          <button className={quietButton} aria-label={`Hapus kunci ${name}`} onClick={remove} disabled={busy}>
            Hapus kunci
          </button>
        </div>
      ) : (
        <form onSubmit={submit} className="mt-3 flex flex-wrap items-center gap-3">
          <input
            className={`${field} min-w-48 flex-1`}
            type="password"
            autoComplete="off"
            aria-label={`Kunci API ${name}`}
            placeholder="Tempel kunci API"
            value={key}
            required
            onChange={(event) => setKey(event.target.value)}
          />
          <button className={button} aria-label={`Simpan kunci ${name}`} disabled={busy || !key.trim()}>
            {busy ? "Memeriksa…" : "Simpan kunci"}
          </button>
          <a className="link" href={site} target="_blank" rel="noopener noreferrer">
            Buat kunci gratis
          </a>
        </form>
      )}
      {error && <Problem>{error}</Problem>}
    </>
  );
}
