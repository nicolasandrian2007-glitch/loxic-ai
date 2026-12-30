import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  changeResearchSettings,
  checkReferences,
  decideSource,
  downloadSources,
  errorMessage,
  getResearch,
  MODES,
  searchPapers,
  SOURCE_KINDS,
  stopResearch,
  type CheckedReference,
  type PaperSource,
  type Research,
  type ResearchSettings,
  type SourceKind,
} from "./api";
import SourceCard from "./SourceCard";
import { AiNotice, button, field, PageHead, primaryButton, Problem, Working } from "./ui";

const STATUSES: Record<CheckedReference["status"], string> = {
  match: "Ditemukan dan cocok",
  differs: "Ditemukan, tetapi datanya berbeda",
  wrong_doi: "DOI-nya salah",
  not_found: "Tidak ditemukan",
  unchecked: "Belum bisa diperiksa",
};

/** The Research Agent: find papers, check references, and decide which sources may be used. */
export default function ResearchPanel({ projectId }: { projectId: number }) {
  const [research, setResearch] = useState<Research | null>(null);
  const [topic, setTopic] = useState("");
  const [references, setReferences] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(
    (signal?: AbortSignal) =>
      getResearch(projectId, signal)
        .then(setResearch)
        .catch((e) => signal?.aborted || setError(errorMessage(e))),
    [projectId],
  );
  useEffect(() => {
    const controller = new AbortController();
    refresh(controller.signal);
    return () => controller.abort();
  }, [refresh]);

  const running = research?.running ?? false;
  const ready = research?.ai === "ready";
  useEffect(() => {
    if (research === null || (!running && ready)) return;
    const timer = window.setInterval(() => refresh(), running ? 1000 : 4000);
    return () => window.clearInterval(timer);
  }, [research === null, running, ready, refresh]);

  async function run(action: () => Promise<unknown>) {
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

  if (research === null) {
    return error && <Problem>{error}</Problem>;
  }

  const { settings, found, approved, rejected } = research;
  const online = settings.mode !== "lokal";
  const last = research.run;
  const save = (changed: ResearchSettings) => run(() => changeResearchSettings(projectId, changed));
  const search = (event: FormEvent) => {
    event.preventDefault();
    run(() => searchPapers(projectId, topic));
  };
  const check = (event: FormEvent) => {
    event.preventDefault();
    run(() => checkReferences(projectId, references));
  };
  const decide = (source: PaperSource, state: PaperSource["state"]) => {
    const { issues } = source;
    if (
      state === "approved" &&
      issues.length > 0 &&
      !window.confirm(`Sumber ini perlu persetujuan khusus:\n\n- ${issues.join("\n- ")}\n\nTetap setujui?`)
    )
      return;
    run(() => decideSource(projectId, source.id, state, state === "approved" ? issues : []));
  };
  const cards = (sources: PaperSource[]) => (
    <ol className="mt-2 rows">
      {sources.map((source) => (
        <SourceCard key={source.id} source={source} disabled={busy || running} onDecide={decide} />
      ))}
    </ol>
  );

  return (
    <section>
      <PageHead title="Sumber">Hanya sumber yang Anda setujui yang boleh dipakai saat menulis draf.</PageHead>
      <h2 className="font-medium">Dari mana sumber boleh diambil</h2>
      <fieldset className="rows mt-3 grid sm:grid-cols-3 [&>label+label]:border-t [&>label+label]:border-line sm:[&>label+label]:border-t-0 sm:[&>label+label]:border-l" disabled={busy}>
        <legend className="sr-only">Mode sumber</legend>
        {(Object.keys(MODES) as (keyof typeof MODES)[]).map((mode) => (
          <label key={mode} className="flex cursor-pointer gap-3 p-4 text-sm transition-colors hover:bg-raised">
            <input
              type="radio"
              name="mode"
              className="mt-1"
              checked={settings.mode === mode}
              onChange={() => save({ ...settings, mode })}
            />
            <span>
              {MODES[mode].name}
              <span className="block text-muted">{MODES[mode].explanation}</span>
            </span>
          </label>
        ))}
      </fieldset>

      {online && (
        <>
          <Rules key={JSON.stringify(settings.rules)} settings={settings} disabled={busy} onSave={save} />

          <h2 className="mt-10 font-medium">Cari jurnal</h2>
          <p className="mt-1 text-sm text-muted">
            Hanya kata kunci yang dikirim ke Crossref, OpenAlex, dan DOAJ. Isi dokumen Anda tidak ikut terkirim.
          </p>
          <AiNotice ai={research.ai} model={research.model} />
          <form onSubmit={search} className="mt-3 flex gap-3">
            <input
              className={`${field} min-w-0 flex-1`}
              aria-label="Topik yang dicari"
              placeholder="Contoh: pemantauan kualitas air kolam ikan dengan IoT"
              value={topic}
              minLength={3}
              maxLength={300}
              required
              onChange={(event) => setTopic(event.target.value)}
            />
            <button className={primaryButton} disabled={busy || running || !ready}>
              Cari
            </button>
          </form>

          <details className="mt-6">
            <summary className="font-medium">Periksa referensi yang sudah ada</summary>
            <form onSubmit={check} className="mt-2 pl-6">
              <p className="text-sm text-muted">
                Tempelkan DOI atau daftar pustaka, satu referensi per baris, paling banyak 30. Teks yang Anda tempel
                dikirim ke katalog untuk dicocokkan.
              </p>
              <textarea
                className={`${field} mt-3 block h-36 w-full`}
                aria-label="Referensi yang diperiksa"
                value={references}
                minLength={6}
                maxLength={20000}
                required
                onChange={(event) => setReferences(event.target.value)}
              />
              <button className={`${button} mt-3`} disabled={busy || running}>
                Periksa referensi
              </button>
            </form>
          </details>
        </>
      )}

      {running && (
        <Working onStop={() => run(() => stopResearch(projectId))}>{research.step || "Memulai"}…</Working>
      )}
      {(error ?? research.error) && <Problem>{error ?? research.error}</Problem>}

      {last && !running && (
        <div className="mt-10">
          <h2 className="font-medium break-words">
            {last.kind === "search" ? `Hasil untuk “${last.topic}”` : "Hasil pemeriksaan referensi"}
          </h2>
          {last.kind === "search" && (
            <p className="mt-1 text-sm break-words text-muted">Kata kunci yang dikirim: {last.queries.join(" · ")}</p>
          )}
          {last.problems.map((problem) => (
            <p key={problem} className="mt-1 text-sm text-bad">
              {problem} Hasil ini dari katalog lainnya.
            </p>
          ))}
          {last.kind === "check" && <References references={last.references} />}
          {found.length > 0 ? (
            <>
              <p className="mt-3 text-sm text-muted">
                {last.kind === "search"
                  ? "Mulai dari yang paling sesuai. Baca abstraknya dahulu sebelum menyetujui."
                  : "Karya yang ditemukan. Setujui yang ingin Anda pakai."}
              </p>
              {cards(found)}
            </>
          ) : (
            last.kind === "search" && (
              <p className="mt-3 text-sm text-muted">
                {last.known > 0
                  ? "Tidak ada yang baru."
                  : "Tidak ditemukan karya yang sesuai. Coba topik yang lebih umum atau istilah lain."}
              </p>
            )
          )}
          {last.known > 0 && (
            <p className="mt-3 text-sm text-muted">
              {last.known} hasil lain sudah pernah Anda setujui atau tolak, dan ada di daftar di bawah.
            </p>
          )}
        </div>
      )}

      <div className="mt-10 flex items-center justify-between gap-4">
        <h2 className="font-medium">Sumber yang disetujui ({approved.length})</h2>
        {approved.length > 0 && (
          <button className={button} onClick={() => run(() => downloadSources(projectId))} disabled={busy}>
            Unduh untuk Mendeley/Zotero
          </button>
        )}
      </div>
      {approved.length > 0 ? (
        cards(approved)
      ) : (
        <p className="mt-2 text-sm text-muted">
          Belum ada sumber yang Anda setujui.
        </p>
      )}

      {rejected.length > 0 && (
        <details className="mt-6">
          <summary className="text-sm text-muted">{rejected.length} sumber ditolak</summary>
          {cards(rejected)}
        </details>
      )}
    </section>
  );
}

function References({ references }: { references: CheckedReference[] }) {
  return (
    <>
      <ol className="mt-3 rows text-sm">
        {references.map((reference, number) => (
          <li key={number}>
            <p className={reference.status === "match" ? "" : "text-bad"}>{STATUSES[reference.status]}</p>
            {reference.differences.length > 0 && (
              <p className="mt-1 break-words">{reference.differences.join("; ")}.</p>
            )}
            <p className="mt-1 break-words text-muted">{reference.text}</p>
          </li>
        ))}
      </ol>
      {references.some((reference) => reference.status === "not_found" || reference.status === "wrong_doi") && (
        <p className="mt-3 text-sm text-muted">
          Yang tidak ditemukan belum tentu palsu: buku lokal, skripsi, dan jurnal kecil sering tidak ada di katalog ini.
          Cari sendiri karya aslinya sebelum Anda mengutipnya.
        </p>
      )}
      {references.some((reference) => reference.status === "differs") && (
        <p className="mt-3 text-sm text-muted">Tahun yang berbeda bisa berarti edisi atau versi lain dari karya itu.</p>
      )}
    </>
  );
}

type RulesProps = { settings: ResearchSettings; disabled: boolean; onSave: (changed: ResearchSettings) => void };

function Rules({ settings, disabled, onSave }: RulesProps) {
  const [rules, setRules] = useState(settings.rules);
  const changed = JSON.stringify(rules) !== JSON.stringify(settings.rules);
  const toggle = (kind: SourceKind) =>
    setRules({
      ...rules,
      kinds: (Object.keys(SOURCE_KINDS) as SourceKind[]).filter((k) => (k === kind) !== rules.kinds.includes(k)),
    });

  return (
    <details className="mt-6">
      <summary className="font-medium">Kriteria sumber</summary>
      <form
        className="mt-2 space-y-4 pl-6 text-sm"
        onSubmit={(event) => {
          event.preventDefault();
          onSave({ ...settings, rules });
        }}
      >
        <p className="text-muted">
          Sesuaikan dengan aturan kampus Anda. Sumber di luar kriteria tetap ditampilkan, tetapi perlu persetujuan khusus.
        </p>
        <label className="flex items-center gap-3">
          Terbit sejak
          <input
            className={`${field} w-28`}
            type="number"
            min={1900}
            max={2100}
            placeholder="bebas"
            value={rules.year_from ?? ""}
            onChange={(event) => setRules({ ...rules, year_from: event.target.value ? Number(event.target.value) : null })}
          />
        </label>
        <fieldset className="flex flex-wrap gap-x-5 gap-y-2">
          <legend className="mb-2">Jenis yang diterima</legend>
          {(Object.keys(SOURCE_KINDS) as SourceKind[]).map((kind) => (
            <label key={kind} className="flex cursor-pointer items-center gap-2">
              <input type="checkbox" checked={rules.kinds.includes(kind)} onChange={() => toggle(kind)} />
              {SOURCE_KINDS[kind]}
            </label>
          ))}
        </fieldset>
        <label className="flex cursor-pointer items-center gap-2">
          <input
            type="checkbox"
            checked={rules.require_doi}
            onChange={(event) => setRules({ ...rules, require_doi: event.target.checked })}
          />
          Harus punya DOI
        </label>
        <button className={button} disabled={disabled || !changed || rules.kinds.length === 0}>
          Simpan kriteria
        </button>
      </form>
    </details>
  );
}
