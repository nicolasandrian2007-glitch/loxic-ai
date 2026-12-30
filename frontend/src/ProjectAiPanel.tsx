import { useEffect, useState } from "react";
import {
  AI_SERVICES,
  allowCloud,
  errorMessage,
  listCloudModels,
  stopCloud,
  type AiService,
  type CloudModel,
  type ProjectAi,
} from "./api";
import { button, field, PageHead, primaryButton, Problem } from "./ui";

const price = new Intl.NumberFormat("id-ID", { maximumFractionDigits: 3 });
const costOf = (model: CloudModel) =>
  model.free
    ? "gratis"
    : model.price_in === null
      ? "harga tidak diketahui"
      : `US$${price.format(model.price_in)} dan US$${price.format(model.price_out!)} per 1 juta token`;

type Props = { projectId: number; ai: ProjectAi; onChanged: () => Promise<void> };

/** Where the AI for this project runs. Sending text away needs the user's explicit yes. */
export default function ProjectAiPanel({ projectId, ai, onChanged }: Props) {
  const [service, setService] = useState<AiService | null>(ai.cloud?.service ?? ai.keys[0] ?? null);
  const [models, setModels] = useState<CloudModel[] | null>(null);
  const [model, setModel] = useState(ai.cloud?.model ?? "");
  const [agreed, setAgreed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (service === null) return;
    let current = true;
    setModels(null);
    setError(null);
    listCloudModels(service)
      .then((found) => {
        if (!current) return;
        setModels(found);
        setModel((before) => (found.some((item) => item.id === before) ? before : (found[0]?.id ?? "")));
      })
      .catch((e) => current && setError(errorMessage(e)));
    return () => {
      current = false;
    };
  }, [service]);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      setAgreed(false);
      await onChanged();
    } catch (e) {
      setError(errorMessage(e));
    }
    setBusy(false);
  }
  const same = ai.cloud?.service === service && ai.cloud?.model === model;
  const chosen = models?.find((item) => item.id === model);

  return (
    <section>
      <PageHead title="AI proyek ini">
        {ai.cloud
          ? "AI online membantu di proyek ini. Potongan isi dokumen Anda dikirim ke layanan yang Anda pilih."
          : "Semua dikerjakan AI di komputer ini. Isi dokumen Anda tidak dikirim ke mana pun."}
      </PageHead>

      {ai.cloud && (
        <div className="card mb-8 flex flex-wrap items-center justify-between gap-4 p-4 text-sm">
          <p>
            Dibantu <span className="font-medium">{AI_SERVICES[ai.cloud.service].name}</span>, model {ai.cloud.model}
          </p>
          <button className={primaryButton} disabled={busy} onClick={() => run(() => stopCloud(projectId))}>
            Kembali ke AI lokal saja
          </button>
        </div>
      )}

      <h2>{ai.cloud ? "Ganti layanan atau model" : "Izinkan AI online"}</h2>
      {service === null ? (
        <div className="card mt-3 flex flex-wrap items-center justify-between gap-4 p-4 text-sm">
          <p>Belum ada kunci API. Beberapa layanan punya paket gratis untuk dicoba.</p>
          <a className={button} href="#/ai">
            Buka Model AI
          </a>
        </div>
      ) : (
        <form
          className="card mt-3 space-y-4 p-4 text-sm"
          onSubmit={(event) => {
            event.preventDefault();
            run(() => allowCloud(projectId, { service, model }));
          }}
        >
          <div className="grid gap-4 sm:grid-cols-[200px_1fr]">
            <label>
              Layanan
              <select
                className={`${field} mt-1 block w-full`}
                value={service}
                onChange={(event) => {
                  setService(event.target.value as AiService);
                  setAgreed(false);
                }}
              >
                {ai.keys.map((key) => (
                  <option key={key} value={key}>
                    {AI_SERVICES[key].name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Model
              <select
                className={`${field} mt-1 block w-full`}
                value={model}
                disabled={!models?.length}
                onChange={(event) => setModel(event.target.value)}
              >
                {models === null && <option value={model}>{error ? "Tidak bisa dimuat" : "Memuat daftar model…"}</option>}
                {models?.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name}
                    {item.free ? " (gratis)" : ""}
                  </option>
                ))}
              </select>
            </label>
          </div>
          {chosen && (
            <p className="text-muted">
              {chosen.free
                ? "Model ini gratis."
                : service === "openrouter"
                  ? `Dibayar dari kredit Anda: ${costOf(chosen)} (dibaca dan ditulis).`
                  : `Bila akun Anda berbayar: ${costOf(chosen)}${chosen.price_in === null ? "" : " (dibaca dan ditulis)"}. Pada paket gratis tidak ada biaya.`}
            </p>
          )}

          <div className="border-t border-line pt-4">
            <p className="font-medium">Yang dikirim ke {AI_SERVICES[service].name}</p>
            <ul className="mt-2 max-w-[75ch] list-disc space-y-1 pl-5 text-soft">
              <li>Pertanyaan dan tugas Anda, judul dokumen, dan susunan bab</li>
              <li>Nama file dan potongan isi dokumen yang diperlukan untuk menjawab atau menulis</li>
              <li>Abstrak sumber internet yang Anda setujui</li>
            </ul>
            <p className="mt-3 max-w-[75ch] text-soft">
              Tetap di komputer ini: file aslinya, pencarian di dokumen, dan, selama Ollama siap, pemeriksaan kalimat serta
              pembacaan data tiap file. Jika layanan ini gagal atau kuotanya habis, AI lokal melanjutkan.
            </p>
            <p className={`mt-3 max-w-[75ch] ${AI_SERVICES[service].trains ? "text-bad" : "text-soft"}`}>
              {AI_SERVICES[service].privacy}
            </p>
          </div>
          <label className="flex gap-3">
            <input type="checkbox" className="mt-1" checked={agreed} onChange={(event) => setAgreed(event.target.checked)} />
            Saya mengizinkan isi dokumen proyek ini dikirim ke {AI_SERVICES[service].name}, dan data orang lain di dalamnya
            boleh dibagikan
          </label>
          <button className={button} disabled={busy || !agreed || !chosen || same}>
            Pakai di proyek ini
          </button>
        </form>
      )}
      {error && <Problem>{error}</Problem>}
    </section>
  );
}
