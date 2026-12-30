import { useEffect, useState } from "react";
import { File, FileSpreadsheet, FileText, Folder as FolderIcon } from "lucide-react";
import { errorMessage, listFiles, type Entry, type Folder } from "./api";
import DocumentView from "./DocumentView";
import TidyPanel from "./TidyPanel";
import { Problem } from "./ui";

const dateFormat = new Intl.DateTimeFormat("id-ID", { dateStyle: "medium" });
const numberFormat = new Intl.NumberFormat("id-ID", { maximumFractionDigits: 1 });

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 ** 2) return `${numberFormat.format(bytes / 1024)} KB`;
  return `${numberFormat.format(bytes / 1024 ** 2)} MB`;
}

const iconFor = (entry: Entry) =>
  entry.kind === "folder" ? FolderIcon : /\.(csv|xlsx?)$/i.test(entry.name) ? FileSpreadsheet : entry.readable ? FileText : File;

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
    <section className="mt-10">
      <nav aria-label="Lokasi folder" className="flex flex-wrap gap-2 font-medium">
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
      {error && <Problem>{error}</Problem>}
      {entries?.length === 0 && <p className="mt-4 text-sm text-muted">Folder ini kosong.</p>}
      {entries && entries.length > 0 && (
        <div className="card mt-4 overflow-x-auto px-4">
        <table className="w-full text-left text-sm">
          <thead className="text-muted">
            <tr className="border-b border-line">
              <th className="py-2 font-normal">Nama</th>
              <th className="py-2 pl-4 text-right font-normal">Ukuran</th>
              <th className="py-2 pl-4 text-right font-normal">Diubah</th>
            </tr>
          </thead>
          <tbody>
            {entries.map((entry) => (
              <tr key={entry.name} className="border-b border-line last:border-0">
                <td className="flex min-w-48 gap-3 py-2 break-all">
                  <FileIcon entry={entry} />
                  {entry.kind === "folder" ? (
                    <button
                      className="link text-left font-medium"
                      onClick={() => setParts([...parts, entry.name])}
                    >
                      {entry.name}/
                    </button>
                  ) : entry.readable ? (
                    <button
                      className="link text-left"
                      onClick={() => setOpenFile(entry.name)}
                    >
                      {entry.name}
                    </button>
                  ) : (
                    <span className="text-muted">{entry.name}</span>
                  )}
                </td>
                <td className="py-2 pl-4 text-right whitespace-nowrap text-muted tabular-nums">
                  {entry.size === null ? "" : formatSize(entry.size)}
                </td>
                <td className="py-2 pl-4 text-right whitespace-nowrap text-muted tabular-nums">
                  {dateFormat.format(entry.modified * 1000)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      )}
      {entries?.some((entry) => entry.kind === "file" && !entry.readable) && (
        <p className="mt-4 text-sm text-muted">
          File berwarna redup belum bisa dibaca. LOXIC.AI membaca PDF, DOCX, CSV, dan XLSX.
        </p>
      )}
    </section>
  );
}

function FileIcon({ entry }: { entry: Entry }) {
  const Icon = iconFor(entry);
  return <Icon aria-hidden="true" className="h-6 w-4 shrink-0 text-muted" strokeWidth={1.5} />;
}
