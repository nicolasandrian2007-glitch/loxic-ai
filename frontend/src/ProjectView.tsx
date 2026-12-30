import { useEffect, useState } from "react";
import { Cpu, FolderOpen, Library, ListTree, MessageSquareText, PenLine, Trash2, UsersRound } from "lucide-react";
import {
  allowFolder,
  chooseFolder,
  deleteProject,
  disallowFolder,
  DOC_TYPES,
  errorMessage,
  getProject,
  getProjectAi,
  AI_SERVICES,
  type CitedPlace,
  type Folder,
  type Project,
  type ProjectAi,
} from "./api";
import ChatPanel from "./ChatPanel";
import DocumentView from "./DocumentView";
import FileBrowser from "./FileBrowser";
import OfficePanel from "./OfficePanel";
import ProjectAiPanel from "./ProjectAiPanel";
import ResearchPanel from "./ResearchPanel";
import SearchPanel from "./SearchPanel";
import TemplatePanel from "./TemplatePanel";
import WritingPanel from "./WritingPanel";
import Shell, { NavItem } from "./Shell";
import { button, PageHead, primaryButton, Problem, quietButton } from "./ui";
import type { Connection } from "./useHealth";

const TABS = {
  kantor: { label: "Agent Office", icon: UsersRound },
  dokumen: { label: "Dokumen", icon: FolderOpen },
  tanya: { label: "Tanya", icon: MessageSquareText },
  sumber: { label: "Sumber", icon: Library },
  template: { label: "Template", icon: ListTree },
  tulis: { label: "Tulis", icon: PenLine },
  ai: { label: "AI proyek ini", icon: Cpu },
} as const;

export default function ProjectView({ projectId, connection }: { projectId: number; connection: Connection }) {
  const [project, setProject] = useState<Project | null>(null);
  const [ai, setAi] = useState<ProjectAi | null>(null);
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
    getProjectAi(projectId, controller.signal)
      .then(setAi)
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

  const nav = project && (
    <>
      <div className="mt-4 px-3 lg:mt-6">
        <p className="line-clamp-3 font-medium break-words">{project.name}</p>
        <p className="mt-1 text-sm text-muted">{DOC_TYPES[project.doc_type]}</p>
        {/* Always in sight, because text leaves this computer. */}
        {ai?.cloud && <p className="mt-1 text-sm text-bad">AI online: {AI_SERVICES[ai.cloud.service].name}</p>}
      </div>
      <nav aria-label="Proyek" className="mt-3 flex gap-1 overflow-x-auto lg:flex-col">
        {(Object.keys(TABS) as (keyof typeof TABS)[]).map((name) => (
          <NavItem
            key={name}
            {...TABS[name]}
            active={tab === name}
            onClick={() => {
              if (name !== tab && unsaved && !window.confirm("Perubahan template belum disimpan. Tinggalkan saja?")) return;
              setTab(name);
              setFound(null);
            }}
          />
        ))}
      </nav>
    </>
  );

  return (
    <Shell connection={connection} page="project" nav={nav} wide={tab === "tulis"}>
      {error && (
        <div className="mb-6">
          <Problem>{error}</Problem>
        </div>
      )}
      {project && (
        <>
          {/* Mounted when opened, so it always starts from the current state. */}
          {tab === "kantor" && <OfficePanel projectId={projectId} onShow={setTab} />}

          {tab === "tanya" && (
            <div hidden={found !== null}>
              <ChatPanel
                projectId={projectId}
                folders={project.folders}
                moves={moves}
                cloud={ai?.cloud ?? null}
                onOpen={setFound}
                onShowDocuments={() => setTab("dokumen")}
              />
            </div>
          )}

          {tab === "ai" && ai && (
            <ProjectAiPanel projectId={projectId} ai={ai} onChanged={() => getProjectAi(projectId).then(setAi)} />
          )}

          {tab === "sumber" && <ResearchPanel projectId={projectId} />}

          {tab === "template" && (
            <div hidden={found !== null}>
              <TemplatePanel project={project} moves={moves} onOpen={setFound} onDirty={setUnsaved} />
            </div>
          )}

          {tab === "tulis" && (
            <div hidden={found !== null}>
              <WritingPanel projectId={projectId} cloud={ai?.cloud ?? null} onOpen={setFound} onShow={setTab} />
            </div>
          )}

          <section hidden={tab !== "dokumen" || found !== null}>
            <PageHead
              title="Dokumen"
              action={
                <button className={primaryButton} onClick={addFolder} disabled={busy}>
                  Tambah folder
                </button>
              }
            >
              LOXIC.AI hanya membaca folder yang Anda izinkan di sini.
            </PageHead>
            {project.folders.length === 0 ? (
              <p className="card p-4 text-soft">
                LOXIC.AI belum bisa melihat file apa pun. Tambahkan folder penelitian yang boleh dibaca.
              </p>
            ) : (
              <ul className="rows">
                {project.folders.map((folder) => (
                  <li key={folder.id} className={`flex items-center p-0! ${folder === selected ? "font-medium" : "text-soft"}`}>
                    <button
                      className="flex min-w-0 flex-1 cursor-pointer items-center gap-3 px-4 py-3 text-left text-sm break-all transition-colors hover:bg-raised"
                      aria-pressed={folder === selected}
                      onClick={() => setSelectedId(folder.id)}
                    >
                      <FolderOpen aria-hidden="true" className="size-4 shrink-0" strokeWidth={1.5} />
                      {folder.path}
                    </button>
                    <button
                      className={`${quietButton} mr-2`}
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
              <SearchPanel projectId={projectId} folders={project.folders} moves={moves} shown={tab === "dokumen"} onOpen={setFound} />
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
          {tab === "dokumen" && found === null && (
            <div className="mt-12 border-t border-line pt-4">
              <button className={`${button} text-muted`} onClick={removeProject} disabled={busy}>
                <Trash2 aria-hidden="true" className="size-4" strokeWidth={1.5} />
                Hapus proyek
              </button>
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
    </Shell>
  );
}
