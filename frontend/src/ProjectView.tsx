import { useEffect, useState } from "react";
import {
  allowFolder,
  chooseFolder,
  deleteProject,
  disallowFolder,
  DOC_TYPES,
  errorMessage,
  getProject,
  type CitedPlace,
  type Folder,
  type Project,
} from "./api";
import ChatPanel from "./ChatPanel";
import DocumentView from "./DocumentView";
import FileBrowser from "./FileBrowser";
import OfficePanel from "./OfficePanel";
import ResearchPanel from "./ResearchPanel";
import SearchPanel from "./SearchPanel";
import TemplatePanel from "./TemplatePanel";
import WritingPanel from "./WritingPanel";
import { button, primaryButton } from "./ui";

const TABS = { kantor: "Agent Office", dokumen: "Dokumen", tanya: "Tanya", sumber: "Sumber", template: "Template", tulis: "Tulis" } as const;

export default function ProjectView({ projectId }: { projectId: number }) {
  const [project, setProject] = useState<Project | null>(null);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [found, setFound] = useState<CitedPlace | null>(null);
  const [tab, setTab] = useState<keyof typeof TABS>("dokumen");
  // Counts file moves, because they make shown search results out of date.
  const [moves, setMoves] = useState(0);
  const [unsaved, setUnsaved] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    getProject(projectId, controller.signal)
      .then(setProject)
      .catch((e) => controller.signal.aborted || setError(errorMessage(e)));
    return () => controller.abort();
  }, [projectId]);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  const addFolder = () =>
    run(async () => {
      const { path } = await chooseFolder();
      if (path === null) return;
      const updated = await allowFolder(projectId, path);
      setProject(updated);
      setSelectedId(updated.folders.at(-1)!.id);
    });

  const removeFolder = (folder: Folder) => {
    if (!window.confirm(`Cabut akses ke ${folder.path}?\n\nFile Anda tidak akan dihapus.`)) return;
    run(async () => {
      await disallowFolder(projectId, folder.id);
      setFound(null);
      setProject(await getProject(projectId));
    });
  };

  const removeProject = () => {
    if (!window.confirm(`Hapus proyek "${project?.name}"?\n\nFile Anda tidak akan dihapus, tetapi riwayat pemindahan ikut hilang dan tidak bisa dikembalikan lagi.`)) return;
    run(async () => {
      await deleteProject(projectId);
      window.location.hash = "#/";
    });
  };

  const selected = project?.folders.find((f) => f.id === selectedId) ?? project?.folders[0];

  return (
    <>
      <a href="#/" className="text-sm text-muted hover:text-text">
        Semua proyek
      </a>
      {error && (
        <p role="alert" className="mt-4 text-sm text-bad">
          {error}
        </p>
      )}
      {project && (
        <>
          <div className="mt-3 flex items-start justify-between gap-4">
            <div className="min-w-0">
              <h1 className="text-2xl font-semibold break-words">{project.name}</h1>
              <p className="mt-1 text-sm text-muted">{DOC_TYPES[project.doc_type]}</p>
            </div>
            <button className={button} onClick={removeProject} disabled={busy}>
              Hapus proyek
            </button>
          </div>

          <nav className="mt-6 flex gap-6 border-b border-line text-sm">
            {(Object.keys(TABS) as (keyof typeof TABS)[]).map((name) => (
              <button
                key={name}
                aria-current={tab === name ? "page" : undefined}
                className={`-mb-px cursor-pointer border-b pb-2 ${tab === name ? "border-text" : "border-transparent text-muted hover:text-text"}`}
                onClick={() => {
                  if (name !== tab && unsaved && !window.confirm("Perubahan template belum disimpan. Tinggalkan saja?")) return;
                  setTab(name);
                  setFound(null);
                }}
              >
                {TABS[name]}
              </button>
            ))}
          </nav>

          {/* Mounted when opened, so it always starts from the current state. */}
          {tab === "kantor" && <OfficePanel projectId={projectId} onShow={setTab} />}

          {tab === "tanya" && (
            <div hidden={found !== null}>
              <ChatPanel
                projectId={projectId}
                folders={project.folders}
                moves={moves}
                onOpen={setFound}
                onShowDocuments={() => setTab("dokumen")}
              />
            </div>
          )}

          {tab === "sumber" && <ResearchPanel projectId={projectId} />}

          {tab === "template" && (
            <div hidden={found !== null}>
              <TemplatePanel project={project} moves={moves} onOpen={setFound} onDirty={setUnsaved} />
            </div>
          )}

          {tab === "tulis" && (
            <div hidden={found !== null}>
              <WritingPanel projectId={projectId} onOpen={setFound} onShow={setTab} />
            </div>
          )}

          <section className="mt-8" hidden={tab !== "dokumen"}>
            <div className="flex items-center justify-between gap-4">
              <h2 className="font-medium">Folder yang diizinkan</h2>
              <button className={primaryButton} onClick={addFolder} disabled={busy}>
                Tambah folder
              </button>
            </div>
            {project.folders.length === 0 ? (
              <p className="mt-4 text-sm text-muted">
                LOXIC.AI belum bisa melihat file apa pun. Tambahkan folder penelitian yang boleh dibaca.
              </p>
            ) : (
              <ul className="mt-4 divide-y divide-line rounded-lg border border-line">
                {project.folders.map((folder) => (
                  <li key={folder.id} className={`flex items-center ${folder === selected ? "bg-panel" : ""}`}>
                    <button
                      className="min-w-0 flex-1 cursor-pointer px-4 py-3 text-left text-sm break-all"
                      aria-pressed={folder === selected}
                      onClick={() => setSelectedId(folder.id)}
                    >
                      {folder.path}
                    </button>
                    <button
                      className="cursor-pointer px-4 py-3 text-sm text-muted hover:text-bad"
                      aria-label={`Cabut akses ke ${folder.path}`}
                      onClick={() => removeFolder(folder)}
                      disabled={busy}
                    >
                      Cabut akses
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>

          {/* Kept in place while a result is open, so closing it returns to the same results. */}
          {project.folders.length > 0 && (
            <div hidden={tab !== "dokumen" || found !== null}>
              <SearchPanel projectId={projectId} folders={project.folders} moves={moves} onOpen={setFound} />
              {selected && (
                <FileBrowser
                  key={selected.id}
                  projectId={projectId}
                  folder={selected}
                  onMoved={() => setMoves((previous) => previous + 1)}
                />
              )}
            </div>
          )}
          {found && (
            <DocumentView
              projectId={projectId}
              folderId={found.folder_id}
              path={found.path}
              name={found.path.split("/").at(-1)!}
              from={{ start: found.start, sheet: found.sheet }}
              onClose={() => setFound(null)}
            />
          )}
        </>
      )}
    </>
  );
}
