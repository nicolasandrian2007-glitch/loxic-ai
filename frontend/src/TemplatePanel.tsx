import { useCallback, useEffect, useState } from "react";
import {
  acceptImport,
  checkDraft,
  chooseTemplate,
  discardImport,
  downloadTemplate,
  errorMessage,
  getTemplate,
  importTemplate,
  listDrafts,
  saveTemplate,
  stopTemplateJob,
  type CitedPlace,
  type DocType,
  type DraftFile,
  type Folder,
  type Project,
  type Template,
  type TemplateStatus,
} from "./api";
import StructureResult from "./StructureResult";
import TemplateEditor, { SectionList } from "./TemplateEditor";
import { button, field, primaryButton } from "./ui";

type Props = {
  project: Project;
  moves: number;
  onOpen: (place: CitedPlace) => void;
  /** Tells the page whether leaving would lose unsaved changes. */
  onDirty: (dirty: boolean) => void;
};

/** Choose a structure, adapt it, download it, and compare a draft with it. */
export default function TemplatePanel({ project, moves, onOpen, onDirty }: Props) {
  const projectId = project.id;
  const [status, setStatus] = useState<TemplateStatus | null>(null);
  const [draft, setDraft] = useState<Template | null>(null);
  const [files, setFiles] = useState<DraftFile[]>([]);
  const [choosing, setChoosing] = useState(false);
  const [guide, setGuide] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(
    (signal?: AbortSignal) =>
      getTemplate(projectId, signal)
        .then(setStatus)
        .catch((e) => signal?.aborted || setError(errorMessage(e))),
    [projectId],
  );
  useEffect(() => {
    const controller = new AbortController();
    refresh(controller.signal);
    listDrafts(projectId, controller.signal)
      .then(setFiles)
      .catch((e) => controller.signal.aborted || setError(errorMessage(e)));
    return () => controller.abort();
  }, [refresh, projectId, project.folders, moves]);

  const running = status?.running ?? false;
  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => refresh(), 700);
    return () => window.clearInterval(timer);
  }, [running, refresh]);

  const dirty = draft !== null;
  useEffect(() => {
    onDirty(dirty);
    return () => onDirty(false);
  }, [dirty, onDirty]);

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

  if (status === null) {
    return error && <p role="alert" className="mt-8 text-sm text-bad">{error}</p>;
  }

  const { template, imported, check } = status;
  const replaceable = () =>
    template === null || window.confirm("Ganti template yang sekarang?\n\nPerubahan Anda pada template lama akan hilang.");

  const pick = (key: DocType) => {
    if (!replaceable()) return;
    run(async () => {
      await chooseTemplate(projectId, key);
      setDraft(null);
      setChoosing(false);
    });
  };
  const accept = () => {
    if (!replaceable()) return;
    run(async () => {
      await acceptImport(projectId);
      setDraft(null);
      setChoosing(false);
    });
  };

  const messages = (
    <>
      {running && (
        <div className="mt-6 flex items-center justify-between gap-4 text-sm">
          <p role="status" className="text-muted">
            {status.step || "Memulai"}…
          </p>
          <button className={button} onClick={() => run(() => stopTemplateJob(projectId))}>
            Hentikan
          </button>
        </div>
      )}
      {(error ?? status.error) && (
        <p role="alert" className="mt-4 text-sm text-bad">
          {error ?? status.error}
        </p>
      )}
    </>
  );

  if (imported) {
    return (
      <section className="mt-8">
        <h2 className="font-medium">Template dari {imported.name}</h2>
        <p className="mt-1 text-sm text-muted">{imported.basis}</p>
        <p className="mt-3 text-sm">
          Cocokkan dengan dokumen aslinya. Ada bagian yang mungkin terlewat atau salah tingkat; semuanya bisa Anda ubah
          setelah template dipakai.
        </p>
        {messages}
        <div className="mt-4 flex gap-3">
          <button className={primaryButton} onClick={accept} disabled={busy}>
            Pakai template ini
          </button>
          <button className={button} onClick={() => run(() => discardImport(projectId))} disabled={busy}>
            Buang
          </button>
        </div>
        <SectionList template={imported} />
      </section>
    );
  }

  if (template === null || choosing) {
    // The type chosen for the project comes first.
    const library = [...status.library].sort(
      (a, b) => Number(b.key === project.doc_type) - Number(a.key === project.doc_type),
    );
    return (
      <section className="mt-8">
        <div className="flex items-center justify-between gap-4">
          <h2 className="font-medium">Pilih template</h2>
          {template && (
            <button className={button} onClick={() => setChoosing(false)}>
              Batal
            </button>
          )}
        </div>
        <p className="mt-1 text-sm text-muted">
          Template bawaan memakai susunan yang umum di Indonesia. Aturan kampus Anda tetap yang utama.
        </p>
        {messages}
        <ul className="mt-4 divide-y divide-line rounded-lg border border-line">
          {library.map((item) => (
            <li key={item.key} className="flex items-center justify-between gap-4 px-4 py-3">
              <div>
                <p className="text-sm">
                  {item.name}
                  {item.key === project.doc_type && <span className="text-muted"> (sesuai jenis proyek ini)</span>}
                </p>
                <p className="text-sm text-muted">{item.summary}</p>
              </div>
              <button
                className={button}
                aria-label={`Pakai template ${item.name}`}
                onClick={() => pick(item.key)}
                disabled={busy || running}
              >
                Pakai
              </button>
            </li>
          ))}
        </ul>
        <ImportForm
          files={files}
          folders={project.folders}
          disabled={busy || running}
          aiReady={status.ai === "ready"}
          onImport={(file, kind) => run(() => importTemplate(projectId, file, kind))}
        />
      </section>
    );
  }

  return (
    <>
      <section className="mt-8">
        <div className="flex items-center justify-between gap-4">
          <h2 className="font-medium">{template.name}</h2>
          <button className={button} onClick={() => setChoosing(true)} disabled={busy || running || dirty}>
            Ganti template
          </button>
        </div>
        <p className="mt-1 text-sm text-muted">{template.basis}</p>
        {messages}
        <TemplateEditor
          projectId={projectId}
          template={draft ?? template}
          dirty={dirty}
          disabled={busy || running}
          aiReady={status.ai === "ready"}
          onChange={setDraft}
          onSave={() =>
            run(async () => {
              await saveTemplate(projectId, draft!);
              setDraft(null);
            })
          }
          onCancel={() => setDraft(null)}
        />
      </section>

      <section className="mt-10">
        <h2 className="font-medium">Unduh sebagai Word</h2>
        <p className="mt-1 text-sm text-muted">
          Judul bab, nomor, daftar isi, margin, dan huruf sudah diatur. Setelah menulis, klik kanan daftar isi di Word lalu
          pilih Update Field supaya nomor halamannya terisi.
        </p>
        <label className="mt-3 flex items-center gap-2 text-sm">
          <input type="checkbox" checked={guide} onChange={(event) => setGuide(event.target.checked)} />
          Sertakan panduan isi di tiap bagian (teks miring abu-abu, hapus sebelum dikumpulkan)
        </label>
        <button
          className={`${primaryButton} mt-3`}
          disabled={busy || dirty}
          onClick={() => run(() => downloadTemplate(projectId, `Template ${project.name}`, guide))}
        >
          Unduh DOCX
        </button>
      </section>

      <section className="mt-10">
        <h2 className="font-medium">Periksa susunan draf</h2>
        <p className="mt-1 text-sm text-muted">
          Membandingkan judul-judul bab di draf Anda dengan template ini. Draf hanya dibaca, tidak diubah.
        </p>
        <CheckForm
          files={files}
          folders={project.folders}
          disabled={busy || running || dirty}
          initial={check}
          onCheck={(file) => run(() => checkDraft(projectId, file))}
        />
        {check && !running && <StructureResult check={check} onOpen={onOpen} />}
      </section>
      {dirty && <p className="mt-6 text-sm text-muted">Simpan perubahan template dahulu sebelum mengunduh atau memeriksa.</p>}
    </>
  );
}

const keyOf = (file: DraftFile) => `${file.folder_id}:${file.path}`;

function FileSelect(props: {
  files: DraftFile[];
  folders: Folder[];
  value: string;
  label: string;
  onChange: (value: string) => void;
}) {
  return (
    <select
      className={`${field} min-w-0 flex-1`}
      aria-label={props.label}
      value={props.value}
      onChange={(event) => props.onChange(event.target.value)}
    >
      <option value="">Pilih dokumen…</option>
      {props.folders.map((folder) => (
        <optgroup key={folder.id} label={folder.path}>
          {props.files
            .filter((file) => file.folder_id === folder.id)
            .map((file) => (
              <option key={keyOf(file)} value={keyOf(file)}>
                {file.path}
              </option>
            ))}
        </optgroup>
      ))}
    </select>
  );
}

const NO_FILES = "Belum ada file Word atau PDF di folder proyek ini. Tambahkan foldernya lewat tab Dokumen.";

function CheckForm(props: {
  files: DraftFile[];
  folders: Folder[];
  disabled: boolean;
  initial: DraftFile | null;
  onCheck: (file: DraftFile) => void;
}) {
  const [value, setValue] = useState(props.initial ? keyOf(props.initial) : "");
  const file = props.files.find((candidate) => keyOf(candidate) === value);
  if (props.files.length === 0) return <p className="mt-3 text-sm">{NO_FILES}</p>;
  return (
    <div className="mt-3 flex gap-3">
      <FileSelect files={props.files} folders={props.folders} value={value} label="Draf yang diperiksa" onChange={setValue} />
      <button className={primaryButton} disabled={props.disabled || !file} onClick={() => props.onCheck(file!)}>
        Periksa
      </button>
    </div>
  );
}

function ImportForm(props: {
  files: DraftFile[];
  folders: Folder[];
  disabled: boolean;
  aiReady: boolean;
  onImport: (file: DraftFile, kind: "example" | "guideline") => void;
}) {
  const [value, setValue] = useState("");
  const [kind, setKind] = useState<"example" | "guideline">("guideline");
  const file = props.files.find((candidate) => keyOf(candidate) === value);
  const blocked = kind === "guideline" && !props.aiReady;
  return (
    <div className="mt-8">
      <h3 className="font-medium">Atau ambil dari dokumen kampus</h3>
      {props.files.length === 0 ? (
        <p className="mt-3 text-sm">{NO_FILES}</p>
      ) : (
        <>
          <fieldset className="mt-3 space-y-2 text-sm">
            <legend className="sr-only">Jenis dokumen</legend>
            <label className="flex items-start gap-2">
              <input type="radio" name="kind" className="mt-1" checked={kind === "guideline"} onChange={() => setKind("guideline")} />
              <span>
                Buku pedoman
                <span className="block text-muted">Menjelaskan aturan penulisan. Dibaca AI, sekitar satu menit.</span>
              </span>
            </label>
            <label className="flex items-start gap-2">
              <input type="radio" name="kind" className="mt-1" checked={kind === "example"} onChange={() => setKind("example")} />
              <span>
                Contoh dokumen
                <span className="block text-muted">Susunan babnya sudah benar, misalnya template Word dari kampus.</span>
              </span>
            </label>
          </fieldset>
          <div className="mt-3 flex gap-3">
            <FileSelect files={props.files} folders={props.folders} value={value} label="Dokumen kampus" onChange={setValue} />
            <button className={primaryButton} disabled={props.disabled || !file || blocked} onClick={() => props.onImport(file!, kind)}>
              Ambil susunannya
            </button>
          </div>
          {blocked && <p className="mt-2 text-sm text-bad">Membaca pedoman memerlukan AI lokal. Buka Ollama dari menu Start.</p>}
        </>
      )}
    </div>
  );
}
