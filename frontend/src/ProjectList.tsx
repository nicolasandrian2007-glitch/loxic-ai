import { useEffect, useState, type FormEvent } from "react";
import { createProject, DOC_TYPES, errorMessage, listProjects, type DocType, type Project } from "./api";
import { field, primaryButton } from "./ui";
import { projectLink } from "./useRoute";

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
      <h1 className="text-2xl font-semibold">Proyek</h1>
      <NewProjectForm />
      {error && (
        <p role="alert" className="mt-6 text-sm text-bad">
          {error}
        </p>
      )}
      {projects?.length === 0 && (
        <p className="mt-8 text-muted">Belum ada proyek. Buat proyek pertama Anda di atas.</p>
      )}
      {projects && projects.length > 0 && (
        <ul className="mt-8 divide-y divide-line rounded-lg border border-line bg-panel">
          {projects.map((project) => (
            <li key={project.id}>
              <a href={projectLink(project.id)} className="flex justify-between gap-4 px-5 py-4 hover:bg-line">
                <span className="min-w-0 break-words">{project.name}</span>
                <span className="shrink-0 text-sm text-muted">{DOC_TYPES[project.doc_type]}</span>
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
    <form onSubmit={submit} className="mt-6">
      <div className="flex flex-wrap items-end gap-3">
        <label className="flex min-w-60 flex-1 flex-col gap-1.5 text-sm">
          Nama proyek
          <input
            className={field}
            value={name}
            onChange={(e) => setName(e.target.value)}
            maxLength={120}
            required
          />
        </label>
        <label className="flex flex-col gap-1.5 text-sm">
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
      {error && (
        <p role="alert" className="mt-3 text-sm text-bad">
          {error}
        </p>
      )}
    </form>
  );
}
