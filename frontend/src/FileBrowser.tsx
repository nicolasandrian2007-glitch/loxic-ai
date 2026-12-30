import { useEffect, useState } from "react";
import { errorMessage, listFiles, type Entry, type Folder } from "./api";
import DocumentView from "./DocumentView";
import TidyPanel from "./TidyPanel";

const dateFormat = new Intl.DateTimeFormat("id-ID", { dateStyle: "medium" });
const numberFormat = new Intl.NumberFormat("id-ID", { maximumFractionDigits: 1 });

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 ** 2) return `${numberFormat.format(bytes / 1024)} KB`;
  return `${numberFormat.format(bytes / 1024 ** 2)} MB`;
}

type Props = { projectId: number; folder: Folder; onMoved: () => void };

export default function FileBrowser({ projectId, folder, onMoved }: Props) {
  const [parts, setParts] = useState<string[]>([]);
  const [entries, setEntries] = useState<Entry[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [openFile, setOpenFile] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const path = parts.join("/");

  useEffect(() => {
    const controller = new AbortController();
    setEntries(null);
    setError(null);
    listFiles(projectId, folder.id, path, controller.signal)
      .then(setEntries)
      .catch((e) => controller.signal.aborted || setError(errorMessage(e)));
    return () => controller.abort();
  }, [projectId, folder.id, path, version]);

  if (openFile !== null) {
    return (
      <DocumentView
        projectId={projectId}
        folderId={folder.id}
        path={[...parts, openFile].join("/")}
        name={openFile}
        onClose={() => setOpenFile(null)}
      />
    );
  }

  const crumbs = [folder.path.split("\\").at(-1)!, ...parts];

  return (
    <section className="mt-8">
      <nav aria-label="Lokasi folder" className="flex flex-wrap gap-2 text-sm">
        {crumbs.map((name, depth) => (
          <span key={depth} className="flex gap-2">
            {depth > 0 && <span className="text-muted">/</span>}
            {depth === crumbs.length - 1 ? (
              <span aria-current="location">{name}</span>
            ) : (
              <button
                className="cursor-pointer text-muted hover:text-text"
                onClick={() => setParts(parts.slice(0, depth))}
              >
                {name}
              </button>
            )}
          </span>
        ))}
      </nav>
      <TidyPanel
        projectId={projectId}
        folder={folder}
        path={path}
        onMoved={() => {
          setVersion((previous) => previous + 1);
          onMoved();
        }}
      />
      {error && (
        <p role="alert" className="mt-4 text-sm text-bad">
          {error}
        </p>
      )}
      {entries?.length === 0 && <p className="mt-4 text-sm text-muted">Folder ini kosong.</p>}
      {entries && entries.length > 0 && (
        <table className="mt-4 w-full text-left text-sm">
          <thead className="text-muted">
            <tr className="border-b border-line">
              <th className="py-2 font-normal">Nama</th>
              <th className="py-2 pl-4 text-right font-normal">Ukuran</th>
              <th className="py-2 pl-4 text-right font-normal">Diubah</th>
            </tr>
          </thead>
          <tbody>
            {entries.map((entry) => (
              <tr key={entry.name} className="border-b border-line">
                <td className="py-2.5 break-all">
                  {entry.kind === "folder" ? (
                    <button
                      className="cursor-pointer text-left font-medium hover:underline"
                      onClick={() => setParts([...parts, entry.name])}
                    >
                      {entry.name}/
                    </button>
                  ) : entry.readable ? (
                    <button
                      className="cursor-pointer text-left hover:underline"
                      onClick={() => setOpenFile(entry.name)}
                    >
                      {entry.name}
                    </button>
                  ) : (
                    <span className="text-muted">{entry.name}</span>
                  )}
                </td>
                <td className="py-2.5 pl-4 text-right whitespace-nowrap text-muted">
                  {entry.size === null ? "" : formatSize(entry.size)}
                </td>
                <td className="py-2.5 pl-4 text-right whitespace-nowrap text-muted">
                  {dateFormat.format(entry.modified * 1000)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {entries?.some((entry) => entry.kind === "file" && !entry.readable) && (
        <p className="mt-4 text-sm text-muted">
          File berwarna redup belum bisa dibaca. LOXIC.AI membaca PDF, DOCX, CSV, dan XLSX.
        </p>
      )}
    </section>
  );
}
