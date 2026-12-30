export type Health = { status: string; version: string; python: string };

export const DOC_TYPES = {
  laporan_praktikum: "Laporan praktikum",
  laporan_proyek: "Laporan proyek",
  makalah: "Makalah",
  proposal_penelitian: "Proposal penelitian",
  skripsi: "Skripsi",
  artikel_ilmiah: "Artikel ilmiah",
} as const;
export type DocType = keyof typeof DOC_TYPES;

export type Folder = { id: number; path: string };
export type Project = {
  id: number;
  name: string;
  doc_type: DocType;
  created_at: string;
  folders: Folder[];
};
export type Entry = {
  name: string;
  kind: "folder" | "file";
  size: number | null;
  modified: number;
  readable: boolean;
};
export type Block = {
  type: "page" | "heading" | "text" | "table";
  text: string | null;
  page: number | null;
  page_label: string | null;
  rows: string[][] | null;
  first_row: number | null;
};
export type DocumentPage = {
  kind: "pdf" | "docx" | "csv" | "xlsx";
  blocks: Block[];
  start: number;
  count: number;
  total: number | null;
  previous: number | null;
  next: number | null;
  sheets: string[];
  notes: string[];
};

async function request<T>(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`/api${path}`, {
    method,
    signal,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    const detail = await response.json().then((data) => data.detail, () => null);
    throw new Error(typeof detail === "string" ? detail : "Permintaan gagal. Periksa isian, lalu coba lagi.");
  }
  return response.status === 204 ? (undefined as T) : response.json();
}

/** Text to show the user for anything a request can throw. */
export function errorMessage(error: unknown): string {
  // fetch() itself throws a TypeError when nothing answers.
  if (error instanceof TypeError || !(error instanceof Error)) return "Backend tidak merespons.";
  return error.message;
}

export const getHealth = (signal?: AbortSignal) => request<Health>("GET", "/health", undefined, signal);
export const listProjects = (signal?: AbortSignal) => request<Project[]>("GET", "/projects", undefined, signal);
export const getProject = (id: number, signal?: AbortSignal) =>
  request<Project>("GET", `/projects/${id}`, undefined, signal);
export const createProject = (name: string, doc_type: DocType) =>
  request<Project>("POST", "/projects", { name, doc_type });
export const deleteProject = (id: number) => request<void>("DELETE", `/projects/${id}`);
export const chooseFolder = () => request<{ path: string | null }>("POST", "/folder-dialog");
export const allowFolder = (projectId: number, path: string) =>
  request<Project>("POST", `/projects/${projectId}/folders`, { path });
export const disallowFolder = (projectId: number, folderId: number) =>
  request<void>("DELETE", `/projects/${projectId}/folders/${folderId}`);
export const listFiles = (projectId: number, folderId: number, path: string, signal?: AbortSignal) =>
  request<Entry[]>(
    "GET",
    `/projects/${projectId}/folders/${folderId}/files?path=${encodeURIComponent(path)}`,
    undefined,
    signal,
  );
export const openDocument = (
  projectId: number,
  folderId: number,
  path: string,
  start: number,
  sheet: number,
  signal?: AbortSignal,
) =>
  request<DocumentPage>(
    "GET",
    `/projects/${projectId}/folders/${folderId}/document?${new URLSearchParams({
      path,
      start: String(start),
      sheet: String(sheet),
    })}`,
    undefined,
    signal,
  );
