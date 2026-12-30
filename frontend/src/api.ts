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

export type TemplateSection = {
  title: string;
  level: 1 | 2 | 3;
  required: boolean;
  numbered: boolean;
  open: boolean;
  purpose: string;
  contents: string[];
  example: string;
  aliases: string[];
};
export const FONTS = ["Times New Roman", "Arial", "Calibri", "Cambria"] as const;
export const NUMBERINGS = { bab: "BAB I, 1.1", angka: "1., 1.1", tanpa: "Tanpa nomor" } as const;
export type TemplateFormat = {
  font: (typeof FONTS)[number];
  size: number;
  spacing: number;
  top: number;
  left: number;
  right: number;
  bottom: number;
};
export type Template = {
  name: string;
  basis: string;
  title: string;
  numbering: keyof typeof NUMBERINGS;
  cover: boolean;
  format: TemplateFormat;
  sections: TemplateSection[];
};
export type HeadingPlace = { title: string; start: number; page: number | null };
export type CheckedSection = {
  title: string;
  level: number;
  required: boolean;
  by_ai: boolean;
  empty: boolean;
  misplaced: boolean;
  found: HeadingPlace | null;
};
export type StructureCheck = {
  folder_id: number;
  path: string;
  outdated: boolean;
  items: CheckedSection[];
  extra: (HeadingPlace & { level: number })[];
  headings: number;
  note: string | null;
};
export type TemplateStatus = {
  ai: IndexStatus["ai"];
  model: string;
  running: boolean;
  step: string;
  error: string | null;
  library: { key: DocType; name: string; summary: string }[];
  template: Template | null;
  imported: Template | null;
  check: StructureCheck | null;
};
export type DraftFile = { folder_id: number; path: string };

const template = (projectId: number) => `/projects/${projectId}/template`;
export const getTemplate = (projectId: number, signal?: AbortSignal) =>
  request<TemplateStatus>("GET", template(projectId), undefined, signal);
export const chooseTemplate = (projectId: number, key: DocType) =>
  request<Template>("POST", template(projectId), { key });
export const saveTemplate = (projectId: number, changed: Template) =>
  request<Template>("PUT", template(projectId), changed);
export const listDrafts = (projectId: number, signal?: AbortSignal) =>
  request<DraftFile[]>("GET", `${template(projectId)}/files`, undefined, signal);
export const importTemplate = (projectId: number, file: DraftFile, kind: "example" | "guideline") =>
  request<void>("POST", `${template(projectId)}/import`, { ...file, kind });
export const acceptImport = (projectId: number) => request<Template>("POST", `${template(projectId)}/import/accept`);
export const discardImport = (projectId: number) => request<void>("DELETE", `${template(projectId)}/import`);
export const stopTemplateJob = (projectId: number) => request<void>("DELETE", `${template(projectId)}/job`);
export const checkDraft = (projectId: number, file: DraftFile) =>
  request<void>("POST", `${template(projectId)}/check`, file);
export const suggestSections = (projectId: number, position: number) =>
  request<string[]>("POST", `${template(projectId)}/sections/${position}/suggestions`);

async function download(path: string, name: string, failure: string): Promise<void> {
  const response = await fetch(`/api${path}`);
  if (!response.ok) throw new Error(failure);
  const address = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = address;
  link.download = name;
  link.click();
  // Not at once: some browsers start reading the file only after the click.
  window.setTimeout(() => URL.revokeObjectURL(address), 10_000);
}
export const downloadTemplate = (projectId: number, name: string, guide: boolean) =>
  download(`${template(projectId)}/docx?guide=${guide}`, `${name}.docx`, "File Word gagal dibuat. Coba lagi.");

export const MODES = {
  lokal: {
    name: "Hanya dokumen lokal",
    explanation: "Internet tidak dipakai sama sekali.",
  },
  dasar: {
    name: "Dokumen lokal sebagai dasar",
    explanation: "Saat menulis draf, dokumen Anda diutamakan. Sumber internet yang Anda setujui melengkapi yang kurang.",
  },
  gabungan: {
    name: "Gabungan",
    explanation: "Saat menulis draf, dokumen Anda dan sumber internet yang Anda setujui dipakai setara.",
  },
} as const;
export const SOURCE_KINDS = {
  jurnal: "Artikel jurnal",
  prosiding: "Prosiding",
  buku: "Buku",
  skripsi: "Skripsi atau tesis",
  pracetak: "Pracetak (belum ditelaah)",
  lainnya: "Lainnya",
} as const;
export type SourceKind = keyof typeof SOURCE_KINDS;
export type ResearchSettings = {
  mode: keyof typeof MODES;
  rules: { year_from: number | null; kinds: SourceKind[]; require_doi: boolean };
};
export type PaperSource = {
  id: number;
  state: "found" | "approved" | "rejected";
  doi: string | null;
  title: string;
  authors: string[];
  year: number | null;
  venue: string;
  kind: SourceKind;
  url: string | null;
  pdf_url: string | null;
  abstract: string;
  found_in: string[];
  check: "verified" | "other_details" | "mismatch" | "unregistered" | "no_doi" | "unchecked";
  registered_title: string | null;
  issues: string[];
  accepted: string[];
};
export type CheckedReference = {
  text: string;
  status: "match" | "differs" | "wrong_doi" | "not_found" | "unchecked";
  differences: string[];
  source_id: number | null;
};
export type Research = {
  ai: IndexStatus["ai"];
  model: string;
  running: boolean;
  step: string;
  error: string | null;
  settings: ResearchSettings;
  run: {
    kind: "search" | "check";
    topic: string;
    queries: string[];
    problems: string[];
    references: CheckedReference[];
    known: number;
  } | null;
  found: PaperSource[];
  approved: PaperSource[];
  rejected: PaperSource[];
};

const research = (projectId: number) => `/projects/${projectId}/research`;
export const getResearch = (projectId: number, signal?: AbortSignal) =>
  request<Research>("GET", research(projectId), undefined, signal);
export const changeResearchSettings = (projectId: number, settings: ResearchSettings) =>
  request<ResearchSettings>("PUT", `${research(projectId)}/settings`, settings);
export const searchPapers = (projectId: number, topic: string) =>
  request<void>("POST", `${research(projectId)}/search`, { topic });
export const checkReferences = (projectId: number, text: string) =>
  request<void>("POST", `${research(projectId)}/check`, { text });
export const stopResearch = (projectId: number) => request<void>("DELETE", `${research(projectId)}/job`);
export const decideSource = (projectId: number, id: number, state: PaperSource["state"], accepted: string[]) =>
  request<PaperSource>("POST", `${research(projectId)}/sources/${id}/decision`, { state, accepted });
export const downloadSources = (projectId: number) =>
  download(`${research(projectId)}/ris`, "sumber.ris", "Daftar sumber gagal diunduh. Coba lagi.");

export type SourceDetails = { title: string; authors: string[]; year: number | null; venue: string };
export type WritingDocument = SourceDetails & {
  folder_id: number;
  path: string;
  use: boolean;
  kind: "published" | "own" | "notes" | "data" | null;
  by: "ai" | "paper" | "user" | null;
  missing: string[];
};
export type Chapter = {
  position: number;
  title: string;
  number: number | null;
  sections: { title: string; level: number; own: boolean }[];
  draft_id: number | null;
};
export type CitationStyle = "apa" | "ieee";
export type DraftSource = {
  number: number;
  title: string;
  citation: Record<CitationStyle, string>;
  place: ChatSource | null;
  url: string | null;
};
export type DraftSentence = {
  id: number;
  text: string;
  source: number | null;
  quote: string;
  problem: "quote" | "number" | "support" | "no_source" | "unchecked" | "withdrawn" | null;
  confirmed: boolean;
  notes: ("secondary" | "copied")[];
};
export type DraftSection = {
  title: string;
  level: number;
  numbered: boolean;
  by_ai: boolean;
  state: "text" | "empty" | "own" | "heading";
  contents: string[];
  missing: string[];
  paragraphs: DraftSentence[][];
};
export type Draft = {
  id: number;
  document: string;
  title: string;
  number: number | null;
  mode: ResearchSettings["mode"];
  sections: DraftSection[];
  sources: DraftSource[];
  references: Record<CitationStyle, string[]>;
  sentences: number;
  open: number;
};
export type Writing = {
  ai: IndexStatus["ai"];
  model: string;
  running: boolean;
  step: string;
  done: number;
  total: number;
  error: string | null;
  mode: ResearchSettings["mode"];
  has_template: boolean;
  numbering: keyof typeof NUMBERINGS;
  font: TemplateFormat["font"];
  document: string;
  chapters: Chapter[];
  documents: WritingDocument[];
  papers: { title: string; abstract: boolean }[];
  held_back: string[];
  drafts: Draft[];
};

const writing = (projectId: number) => `/projects/${projectId}/writing`;
export const getWriting = (projectId: number, signal?: AbortSignal) =>
  request<Writing>("GET", writing(projectId), undefined, signal);
export const readSourceDetails = (projectId: number) => request<void>("POST", `${writing(projectId)}/documents/read`);
export const changeSourceDetails = (
  projectId: number,
  changed: SourceDetails & Pick<WritingDocument, "folder_id" | "path" | "use">,
) => request<WritingDocument>("PUT", `${writing(projectId)}/documents`, changed);
export const writeDraft = (projectId: number, chapter: number, document: string, wish: string) =>
  request<void>("POST", `${writing(projectId)}/drafts`, { chapter, document, wish });
export const rewriteSection = (projectId: number, draftId: number, position: number, wish: string) =>
  request<void>("POST", `${writing(projectId)}/drafts/${draftId}/sections/${position}`, { wish });
export const changeSentence = (
  projectId: number,
  draftId: number,
  sentenceId: number,
  action: "check" | "confirm" | "delete",
  text?: string,
) => request<void>("POST", `${writing(projectId)}/drafts/${draftId}/sentences/${sentenceId}`, { action, text });
export const deleteDraft = (projectId: number, draftId: number) =>
  request<void>("DELETE", `${writing(projectId)}/drafts/${draftId}`);
export const stopWriting = (projectId: number) => request<void>("DELETE", `${writing(projectId)}/job`);
export const downloadDraft = (projectId: number, draft: Draft, style: CitationStyle) =>
  download(
    `${writing(projectId)}/drafts/${draft.id}/docx?style=${style}`,
    `draf ${draft.title}.docx`,
    "File Word gagal dibuat. Coba lagi.",
  );

export const AGENTS = {
  manager: { name: "Academic Manager", job: "Memahami perintah, membagi tugas, dan menjawab pertanyaan" },
  file_manager: { name: "File Manager", job: "Membaca dan merapikan dokumen di komputer ini" },
  template: { name: "Template", job: "Menjaga susunan bab" },
  research: { name: "Research", job: "Mencari jurnal dan mencocokkan kalimat dengan sumbernya" },
  writing: { name: "Writing", job: "Menulis draf dari sumber yang Anda setujui" },
} as const;
export type AgentKey = keyof typeof AGENTS;
export type Tab = "dokumen" | "tanya" | "sumber" | "template" | "tulis";
export type AgentStep = { agent: AgentKey; text: string; at: number };
export type AgentTask = {
  id: number;
  title: string;
  state: "done" | "paused" | "stopped" | "failed";
  note: string;
  tab: Tab | null;
  started: number;
  seconds: number;
  steps: AgentStep[];
};
export type Office = {
  agents: { key: AgentKey; state: "working" | "waiting" | "idle"; text: string }[];
  running: {
    title: string;
    steps: AgentStep[];
    done: number;
    total: number;
    started: number;
    stopping: boolean;
  } | null;
  elsewhere: boolean;
  waiting: { agent: AgentKey; text: string; tab: Tab }[];
  history: AgentTask[];
};

const office = (projectId: number) => `/projects/${projectId}/office`;
/** `search: false` goes on after a pause, with the sources approved so far. */
export const instructAgents = (projectId: number, text: string, search = true) =>
  request<void>("POST", office(projectId), { text, search });
export const stopAgents = (projectId: number) => request<void>("DELETE", `${office(projectId)}/job`);
export const forgetTasks = (projectId: number) => request<void>("DELETE", `${office(projectId)}/history`);

/** Follow the agents live. Reconnects by itself; call the returned function to stop. */
export function watchOffice(projectId: number, onChange: (office: Office) => void, onLost: () => void): () => void {
  let socket: WebSocket;
  let timer: number | undefined;
  let ended = false;
  const connect = () => {
    socket = new WebSocket(`ws://${window.location.host}/api${office(projectId)}/live`);
    socket.onmessage = (message) => onChange(JSON.parse(message.data));
    socket.onclose = () => {
      if (ended) return;
      onLost();
      timer = window.setTimeout(connect, 1500);
    };
  };
  // Not at once: in development React mounts everything twice, which would open two.
  timer = window.setTimeout(connect, 0);
  return () => {
    ended = true;
    window.clearTimeout(timer);
    socket?.close();
  };
}

/** Online AI services with a free plan. Facts checked on 2026-12-30; they change often. */
export const AI_SERVICES = {
  groq: {
    name: "Groq",
    site: "https://console.groq.com/keys",
    free: "Paket gratis: sekitar 100 permintaan per hari untuk tiap model. Satu draf bab memakai 5 sampai 7.",
    privacy: "Perjanjiannya melarang Groq memakai teks Anda untuk melatih AI. Teks bisa disimpan sampai 30 hari untuk mencari gangguan atau penyalahgunaan.",
    trains: false,
  },
  openrouter: {
    name: "OpenRouter",
    site: "https://openrouter.ai/settings/keys",
    free: "Model bertanda gratis: 50 permintaan per hari, atau 1.000 setelah membeli kredit US$10. Model lain dibayar dari kredit.",
    privacy: "LOXIC.AI hanya memakai penyedia yang menyatakan tidak menyimpan dan tidak melatih AI dengan teks Anda. Karena itu, sebagian model gratis bisa menolak.",
    trains: false,
  },
  gemini: {
    name: "Google Gemini",
    site: "https://aistudio.google.com/apikey",
    free: "Beberapa model Flash gratis. Batas hariannya terlihat di Google AI Studio.",
    privacy: "Pada paket gratis, Google memakai teks Anda untuk mengembangkan produknya, dan peninjau manusia bisa membacanya. Jangan pakai untuk data responden atau naskah yang rahasia.",
    trains: true,
  },
} as const;
export type AiService = keyof typeof AI_SERVICES;
export type AiOverview = {
  local: IndexStatus["ai"];
  local_models: string[];
  missing: string[];
  download: { running: boolean; model: string; done: number; total: number; error: string | null };
  keys: Partial<Record<AiService | "openalex", string>>;
  usage: {
    service: AiService;
    model: string;
    requests: number;
    today: number;
    tokens_in: number;
    tokens_out: number;
    cost: number | null;
  }[];
};
export type CloudChoice = { service: AiService; model: string };
export type CloudModel = { id: string; name: string; free: boolean; price_in: number | null; price_out: number | null };
export type ProjectAi = { cloud: CloudChoice | null; keys: AiService[] };

export const getAiOverview = (signal?: AbortSignal) => request<AiOverview>("GET", "/ai", undefined, signal);
export const downloadModels = () => request<void>("POST", "/ai/download");
export const stopDownload = () => request<void>("DELETE", "/ai/download");
export const saveKey = (service: AiService | "openalex", key: string) =>
  request<void>("PUT", `/ai/keys/${service}`, { key });
export const deleteKey = (service: AiService | "openalex") => request<void>("DELETE", `/ai/keys/${service}`);
export const listCloudModels = (service: AiService) => request<CloudModel[]>("GET", `/ai/services/${service}/models`);
export const getProjectAi = (projectId: number, signal?: AbortSignal) =>
  request<ProjectAi>("GET", `/projects/${projectId}/ai`, undefined, signal);
/** Only call this after the user agreed that the project's text may be sent. */
export const allowCloud = (projectId: number, choice: CloudChoice) =>
  request<void>("PUT", `/projects/${projectId}/ai`, { ...choice, agreed: true });
export const stopCloud = (projectId: number) => request<void>("DELETE", `/projects/${projectId}/ai`);
