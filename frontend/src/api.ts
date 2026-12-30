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
/** Where in a file to open the viewer. */
export type Place = { start: number; sheet: number };
export type IndexStatus = {
  ai: "ready" | "no_ollama" | "no_model";
  running: boolean;
  total: number;
  done: number;
  current: string;
  error: string | null;
  files: number;
  notes: { path: string; note: string }[];
};
/** A passage's place in a file: what to cite, and where to open the viewer. */
export type CitedPlace = Place & {
  folder_id: number;
  path: string;
  page: number | null;
  page_label: string | null;
  section: string | null;
  sheet_name: string | null;
  first_row: number | null;
};
export type SearchResult = CitedPlace & { text: string; score: number; changed: boolean };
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
export const getIndex = (projectId: number, signal?: AbortSignal) =>
  request<IndexStatus>("GET", `/projects/${projectId}/index`, undefined, signal);
export const startIndex = (projectId: number) => request<void>("POST", `/projects/${projectId}/index`);
export const stopIndex = (projectId: number) => request<void>("DELETE", `/projects/${projectId}/index`);
export const searchDocuments = (projectId: number, question: string) =>
  request<SearchResult[]>("GET", `/projects/${projectId}/search?${new URLSearchParams({ q: question })}`);

export const CATEGORIES = {
  teori: "Referensi teori",
  penelitian: "Penelitian terdahulu",
  metode: "Referensi metode",
  dataset: "Dataset",
  draf: "Proposal dan laporan",
  catatan: "Catatan penelitian",
  lainnya: "Lainnya",
} as const;
export type Category = keyof typeof CATEGORIES;
export type TidyItem = {
  id: number;
  source: string;
  target: string;
  category: Category;
  topic: string;
  relevance: "relevan" | "ragu" | "tidak_relevan";
  reason: string;
  state: "proposed" | "moving" | "moved" | "failed" | "undone";
  error: string | null;
};
export type TidyPlan = { id: number; root: string; base: string; applied_at: string | null; items: TidyItem[] };
export type TidyStatus = {
  ai: IndexStatus["ai"];
  model: string;
  running: boolean;
  total: number;
  done: number;
  current: string;
  error: string | null;
  plans: TidyPlan[];
};

const tidy = (projectId: number) => `/projects/${projectId}/tidy`;
export const getTidy = (projectId: number, signal?: AbortSignal) =>
  request<TidyStatus>("GET", tidy(projectId), undefined, signal);
export const proposeTidy = (projectId: number, folder_id: number, path: string) =>
  request<void>("POST", tidy(projectId), { folder_id, path });
export const stopTidy = (projectId: number) => request<void>("DELETE", tidy(projectId));
export const changeTidyItem = (projectId: number, planId: number, itemId: number, category: Category, topic: string) =>
  request<TidyPlan>("PATCH", `${tidy(projectId)}/${planId}/items/${itemId}`, { category, topic });
export const applyTidy = (projectId: number, planId: number, moves: Record<number, string>) =>
  request<TidyPlan>("POST", `${tidy(projectId)}/${planId}/apply`, { moves });
export const undoTidy = (projectId: number, planId: number, item_id: number | null) =>
  request<TidyPlan>("POST", `${tidy(projectId)}/${planId}/undo`, { item_id });
export const discardTidy = (projectId: number, planId: number) =>
  request<void>("DELETE", `${tidy(projectId)}/${planId}`);

export type ChatSource = CitedPlace & { number: number; available: boolean };
export type ChatMessage = {
  id: number;
  role: "user" | "assistant";
  kind: "text" | "answer" | "not_found" | "error";
  text: string;
  statements: { text: string; source: number; quote: string; problem: "quote" | "number" | "support" | null }[];
  sources: ChatSource[];
};
export type Chat = {
  ai: IndexStatus["ai"];
  model: string;
  running: boolean;
  step: string;
  error: string | null;
  files: number;
  messages: ChatMessage[];
};

const chat = (projectId: number) => `/projects/${projectId}/chat`;
export const getChat = (projectId: number, signal?: AbortSignal) =>
  request<Chat>("GET", chat(projectId), undefined, signal);
export const askChat = (projectId: number, text: string) => request<void>("POST", chat(projectId), { text });
export const prepareChat = (projectId: number) => request<void>("POST", `${chat(projectId)}/prepare`);
export const stopChat = (projectId: number) => request<void>("DELETE", `${chat(projectId)}/current`);
export const clearChat = (projectId: number) => request<void>("DELETE", chat(projectId));
