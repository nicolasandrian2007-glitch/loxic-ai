import { useEffect, useState, type FormEvent } from "react";
import { createProject, DOC_TYPES, errorMessage, listProjects, type DocType, type Project } from "./api";
import { field, PageHead, primaryButton, Problem } from "./ui";
import { projectLink } from "./useRoute";

const dateFormat = new Intl.DateTimeFormat("id-ID", { dateStyle: "medium" });

export default function ProjectList() {
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    listProjects(controller.signal)
      .then(setProjects)
      .catch((e) => controller.signal.aborted || setError(errorMessage(e)));
    return () => controller.abort();
  }, []);

  return (
    <>
      <PageHead title="Proyek">Satu proyek untuk satu karya tulis. File Anda tetap di komputer ini.</PageHead>
      <NewProjectForm />
      {error && <Problem>{error}</Problem>}
      {projects?.length === 0 && (
        <p className="mt-8 text-muted">Belum ada proyek. Buat proyek pertama Anda di atas.</p>
      )}
      {projects && projects.length > 0 && (
        // Each project looks like the title page of the work it will become.
        <ul className="mt-10 grid grid-cols-[repeat(auto-fill,minmax(168px,1fr))] gap-6">
          {projects.map((project) => (
            <li key={project.id}>
              <a
                href={projectLink(project.id)}
                className="paper flex aspect-[1/1.414] flex-col items-center justify-between rounded-sm px-4 py-6 text-center font-paper transition-transform hover:-translate-y-1"
              >
                <span className="text-sm text-soft">{DOC_TYPES[project.doc_type]}</span>
                <span className="line-clamp-6 max-w-full text-[17px] leading-6 font-bold break-words">{project.name}</span>
                <span className="text-sm text-muted">{dateFormat.format(new Date(project.created_at))}</span>
              </a>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

function NewProjectForm() {
  const [name, setName] = useState("");
  const [docType, setDocType] = useState<DocType>("skripsi");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const project = await createProject(name, docType);
      window.location.hash = projectLink(project.id);
    } catch (e) {
      setError(errorMessage(e));
      setSaving(false);
    }
  }

  return (
    <form onSubmit={submit} className="card p-4">
      <div className="flex flex-wrap items-end gap-3">
        <label className="flex min-w-60 flex-1 flex-col gap-1 text-sm">
          Nama proyek
          <input
            className={field}
            placeholder="Contoh: Pemantauan Kualitas Air Kolam Ikan Berbasis IoT"
            value={name}
            onChange={(e) => setName(e.target.value)}
            maxLength={120}
            required
          />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          Jenis karya
          <select className={field} value={docType} onChange={(e) => setDocType(e.target.value as DocType)}>
            {Object.entries(DOC_TYPES).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <button className={primaryButton} disabled={saving || !name.trim()}>
          Buat proyek
        </button>
      </div>
      {error && <Problem>{error}</Problem>}
    </form>
  );
}
