import { useEffect, useState } from "react";
import { errorMessage, openDocument, type Block, type DocumentPage, type Place } from "./api";
import { button, field } from "./ui";

const UNITS = { pdf: "Halaman", docx: "Paragraf", csv: "Baris", xlsx: "Baris" } as const;

type Props = {
  projectId: number;
  folderId: number;
  path: string;
  name: string;
  from?: Place;
  onClose: () => void;
};

/** The text LOXIC.AI reads from a file, one screenful at a time. */
export default function DocumentView({ projectId, folderId, path, name, from, onClose }: Props) {
  const [place, setPlace] = useState<Place>(from ?? { start: 0, sheet: 0 });
  const [page, setPage] = useState<DocumentPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    openDocument(projectId, folderId, path, place.start, place.sheet, controller.signal)
      .then(setPage)
      .catch((e) => controller.signal.aborted || setError(errorMessage(e)))
      .finally(() => controller.signal.aborted || setLoading(false));
    return () => controller.abort();
  }, [projectId, folderId, path, place]);

  const goTo = (start: number) => setPlace({ ...place, start });

  const pager = page && page.count > 0 && (
    <div className="mt-4 flex items-center gap-3 text-sm">
      <span className="mr-auto text-muted">
        {UNITS[page.kind]} {page.start + 1}–{page.start + page.count}
        {page.total !== null && ` dari ${page.total}`}
      </span>
      {(page.previous !== null || page.next !== null) && (
        <>
          <button
            className={button}
            disabled={loading || page.previous === null}
            onClick={() => goTo(page.previous!)}
          >
            Sebelumnya
          </button>
          <button className={button} disabled={loading || page.next === null} onClick={() => goTo(page.next!)}>
            Berikutnya
          </button>
        </>
      )}
    </div>
  );

  return (
    <section className="mt-8" aria-busy={loading}>
      <div className="flex items-start justify-between gap-4">
        <h2 className="min-w-0 font-medium break-all">{name}</h2>
        <button className={button} onClick={onClose}>
          Tutup
        </button>
      </div>
      {loading && (
        <p role="status" className="mt-4 text-sm text-muted">
          Membaca file…
        </p>
      )}
      {error && (
        <p role="alert" className="mt-4 text-sm text-bad">
          {error}
        </p>
      )}
      {page && !error && (
        <>
          {page.sheets.length > 1 && (
            <label className="mt-4 flex items-center gap-3 text-sm">
              Lembar
              <select
                className={field}
                value={place.sheet}
                disabled={loading}
                onChange={(event) => setPlace({ start: 0, sheet: Number(event.target.value) })}
              >
                {page.sheets.map((title, index) => (
                  <option key={index} value={index}>
                    {title}
                  </option>
                ))}
              </select>
            </label>
          )}
          {page.notes.map((note) => (
            <p key={note} className="mt-4 rounded-md border border-line bg-panel px-4 py-3 text-sm">
              {note}
            </p>
          ))}
          {pager}
          {page.blocks.length === 0 && <p className="mt-4 text-sm text-muted">Tidak ada isi yang bisa ditampilkan.</p>}
          <div className={loading ? "opacity-50" : ""}>
            {page.blocks.map((block, index) => (
              <BlockView key={`${page.start}-${index}`} block={block} />
            ))}
          </div>
          {page.count > 5 && pager}
        </>
      )}
    </section>
  );
}

function BlockView({ block }: { block: Block }) {
  switch (block.type) {
    case "page":
      return (
        <article className="mt-6 border-t border-line pt-4">
          <h3 className="text-sm text-muted">
            Halaman {block.page}
            {block.page_label && ` (tercetak: ${block.page_label})`}
          </h3>
          {block.text ? (
            <p className="mt-2 leading-relaxed break-words whitespace-pre-wrap">{block.text}</p>
          ) : (
            <p className="mt-2 text-sm text-muted">Tidak ada teks di halaman ini.</p>
          )}
        </article>
      );
    case "heading":
      return <h3 className="mt-6 text-lg font-semibold break-words">{block.text}</h3>;
    case "text":
      return <p className="mt-3 leading-relaxed break-words whitespace-pre-wrap">{block.text}</p>;
    case "table":
      return <Table rows={block.rows!} firstRow={block.first_row} />;
  }
}

function Table({ rows, firstRow }: { rows: string[][]; firstRow: number | null }) {
  const width = Math.max(...rows.map((row) => row.length));
  return (
    <div className="mt-4 overflow-x-auto">
      <table className="text-left text-sm">
        <tbody>
          {rows.map((row, index) => (
            <tr key={index}>
              {firstRow !== null && (
                <th scope="row" className="border border-line bg-panel px-2 py-1.5 text-right font-normal text-muted">
                  {firstRow + index}
                </th>
              )}
              {Array.from({ length: width }, (_, column) => (
                <td key={column} className="max-w-md border border-line px-3 py-1.5 align-top whitespace-pre-wrap">
                  {row[column]}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
