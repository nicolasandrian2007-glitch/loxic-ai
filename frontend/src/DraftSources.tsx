import { useState, type FormEvent } from "react";
import { changeSourceDetails, MODES, type Writing, type WritingDocument } from "./api";
import { button, field } from "./ui";

const KINDS: Record<NonNullable<WritingDocument["kind"]>, string> = {
  published: "karya terbitan",
  own: "tulisan Anda sendiri",
  notes: "catatan atau dokumen lain",
  data: "data",
};
const FILLED_BY: Record<NonNullable<WritingDocument["by"]>, string> = {
  ai: "dibaca AI, periksa lagi",
  paper: "dari sumber yang Anda setujui",
  user: "Anda isi sendiri",
};

type Props = {
  projectId: number;
  writing: Writing;
  disabled: boolean;
  onRun: (action: () => Promise<unknown>) => Promise<boolean>;
  onRead: () => void;
  onShow: (tab: "dokumen" | "sumber") => void;
};

/** What a draft may be based on, and the details needed to cite it. */
export default function DraftSources({ projectId, writing, disabled, onRun, onRead, onShow }: Props) {
  const [editing, setEditing] = useState<string | null>(null);
  const { documents, papers, mode } = writing;
  const used = documents.filter((document) => document.use).length;
  const unread = documents.filter((document) => document.by === null).length;
  const without = papers.filter((paper) => !paper.abstract);
  const usable = papers.length - without.length;

  return (
    <details className="mt-8" open={writing.drafts.length === 0}>
      <summary className="cursor-pointer font-medium">
        Sumber untuk draf ({used} dokumen{usable > 0 && `, ${usable} sumber internet`})
      </summary>
      <p className="mt-2 text-sm text-muted">
        Centang dokumen yang boleh dikutip. Catatan, data, dan tulisan Anda sendiri awalnya tidak dicentang.
      </p>

      {documents.length === 0 ? (
        <div className="mt-3 flex items-center justify-between gap-4 text-sm">
          <p>Belum ada dokumen yang dibaca.</p>
          <button type="button" className={button} onClick={() => onShow("dokumen")}>
            Buka Dokumen
          </button>
        </div>
      ) : (
        <>
          {unread > 0 && (
            <div className="mt-3 flex items-center justify-between gap-4 text-sm">
              <p>{unread} dokumen belum diketahui penulis dan jenisnya. Ini juga dibaca otomatis saat menyusun draf.</p>
              <button className={button} onClick={onRead} disabled={disabled || writing.ai !== "ready"}>
                Baca sekarang
              </button>
            </div>
          )}
          <ul className="mt-3 divide-y divide-line border-y border-line text-sm">
            {documents.map((document) => {
              const key = `${document.folder_id}/${document.path}`;
              const { folder_id, path, title, authors, year, venue } = document;
              const known = [authors.join("; "), year, title, venue].filter(Boolean).join(" · ");
              return (
                <li key={key} className="py-3">
                  <div className="flex items-start gap-3">
                    <input
                      type="checkbox"
                      className="mt-1"
                      aria-label={`Pakai ${path}`}
                      checked={document.use}
                      disabled={disabled}
                      onChange={(event) => {
                        const use = event.target.checked;
                        onRun(() => changeSourceDetails(projectId, { folder_id, path, title, authors, year, venue, use }));
                      }}
                    />
                    <div className="min-w-0 flex-1">
                      <p className="break-all">{path}</p>
                      {document.by !== null && (
                        <p className="mt-0.5 break-words text-muted">
                          {document.kind && `${KINDS[document.kind]}: `}
                          {known || "belum ada data sitasi"} ({FILLED_BY[document.by]})
                        </p>
                      )}
                      {document.use && document.missing.length > 0 && (
                        <p className="mt-0.5 text-bad">Belum lengkap untuk disitasi: {document.missing.join(", ")}</p>
                      )}
                    </div>
                    <button
                      className={button}
                      aria-label={`Ubah data sitasi ${path}`}
                      disabled={disabled}
                      onClick={() => setEditing(editing === key ? null : key)}
                    >
                      Ubah
                    </button>
                  </div>
                  {editing === key && (
                    <DetailsForm
                      document={document}
                      disabled={disabled}
                      onSave={async (details) => {
                        if (await onRun(() => changeSourceDetails(projectId, { folder_id, path, ...details }))) setEditing(null);
                      }}
                    />
                  )}
                </li>
              );
            })}
          </ul>
        </>
      )}

      <p className="mt-4 text-sm">
        {mode === "lokal"
          ? "Mode sumber: hanya dokumen lokal. Sumber internet tidak dipakai."
          : `Mode sumber: ${MODES[mode].name.toLowerCase()}. ${usable} sumber internet yang Anda setujui dipakai lewat abstraknya.`}{" "}
        <button type="button" className="cursor-pointer underline underline-offset-2 hover:text-muted" onClick={() => onShow("sumber")}>
          Buka Sumber
        </button>
      </p>
      {without.length > 0 && (
        <p className="mt-2 text-sm break-words text-muted">
          Tidak bisa dipakai karena abstraknya tidak ada di katalog: {without.map((paper) => paper.title).join("; ")}. Simpan
          PDF-nya ke folder proyek, lalu baca di tab Dokumen.
        </p>
      )}
      {writing.held_back.length > 0 && (
        <p className="mt-2 text-sm break-words text-bad">
          Perlu ditinjau lagi di tab Sumber, jadi belum dipakai: {writing.held_back.join("; ")}
        </p>
      )}
    </details>
  );
}

type FormProps = {
  document: WritingDocument;
  disabled: boolean;
  onSave: (details: Pick<WritingDocument, "title" | "authors" | "year" | "venue" | "use">) => void;
};

function DetailsForm({ document, disabled, onSave }: FormProps) {
  const [authors, setAuthors] = useState(document.authors.join("; "));
  const [year, setYear] = useState(document.year === null ? "" : String(document.year));
  const [title, setTitle] = useState(document.title);
  const [venue, setVenue] = useState(document.venue);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const names = authors.split(";").map((name) => name.trim()).filter(Boolean);
    onSave({ title, authors: names, year: year ? Number(year) : null, venue, use: document.use });
  };
  const input = `${field} mt-1 block w-full`;

  return (
    <form onSubmit={submit} className="mt-3 grid gap-3 pl-7 sm:grid-cols-[1fr_7rem]">
      <label>
        Penulis, pisahkan dengan titik koma
        <input className={input} placeholder="Budi Santoso; Dewi Lestari" value={authors} onChange={(e) => setAuthors(e.target.value)} />
      </label>
      <label>
        Tahun
        <input className={input} type="number" min={1000} max={2200} value={year} onChange={(e) => setYear(e.target.value)} />
      </label>
      <label className="sm:col-span-2">
        Judul
        <input className={input} maxLength={500} value={title} onChange={(e) => setTitle(e.target.value)} />
      </label>
      <label className="sm:col-span-2">
        Nama jurnal atau penerbit
        <input className={input} maxLength={500} value={venue} onChange={(e) => setVenue(e.target.value)} />
      </label>
      <div>
        <button className={button} disabled={disabled}>
          Simpan data sitasi
        </button>
      </div>
    </form>
  );
}
