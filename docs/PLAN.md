# Build plan

One part at a time. A part is finished when its "done when" test passes.

| # | Part | Done when you can... | Status |
|---|---|---|---|
| 1 | Setup and skeleton | Open the app and see the frontend talking to the backend | Done |
| 2 | Projects and safe folders | Create a project, allow a folder, browse only that folder | Done |
| 3 | Document reading | Open PDF, DOCX, CSV, XLSX and see text, with page numbers where available | Done |
| 4 | Local AI and search | Search documents by meaning with the internet off | Done |
| 5 | File Manager Agent | Have files sorted by type and topic, approve them, undo any move | Done |
| 6 | Manager Agent and chat | Ask about documents and get an answer citing file and page | Done |
| 7 | Template Agent | Pick a template, check a draft's structure, export to DOCX | Done |
| 8 | Research Agent | Find real papers, verify DOIs, approve or reject sources | Done |
| 9 | Writing Agent | Get a cited Bab 2 draft with unsupported claims flagged | Done |
| 10 | Agent Office screen | Watch the agents work live | Done |
| 11 | Optional cloud AI | Add an API key, choose models, see costs, fall back to local | Done, tried with a real Groq key |
| 12 | Testing and installer | Measure the KPIs and install it as a Windows app | Done; time saved, SUS and claim support still need students |

**UI redesign:** done after Part 10 with the `unslop` skill. Neutral greys carry the interface;
the green highlighter means "proven" or "an agent is at work", and the red pen "not proven" or
"needs you". A draft is shown as an A4 page with the template's font and numbers. Light or dark
follows Windows. Fonts and icons are bundled, so nothing is loaded from the internet.

Later: Statistical Analyst Agent, Academic QC Agent, custom agents.

## Rules the code must never break

1. Never invent references or research data. If a source is not found, say so.
2. Never use a source outside the project's rules without the user's approval.
3. Never touch a folder the user did not allow.
4. Never move or rename a file without a preview, approval and undo.
5. Never send document content to a cloud model unless the user turned that on for
   the project. It is off by default.

## Decisions

- **Local models first.** Development PC: i5-11400F, 16 GB RAM, RX 6600, so models of
  about 4B to 8B. Ollama sits behind a swappable layer; OpenVINO may come later.
- **Models can live on the HDD.** Code and databases stay on the SSD.
- **The Windows app** (`desktop/`) is a Tauri window around the same backend and interface. The window gives
  its pages no rights at all: there are no Tauri commands, and only the backend's own address may be shown.
  It is built with portable GNU compilers, because Microsoft's need about 5 GB and administrator rights.
- **Python is included** as plain files, not packed into one program, so the document readers and the folder
  window keep working as separate processes, and virus scanners have less reason to complain.
- **Three things only the installed app showed:** links did not open (Tauri's helper starts a hidden PowerShell,
  replaced by a direct call to Windows), the old interface stayed in the window's cache after an update, and
  updates left files of the old version behind. All three are fixed.
- **The backend ends with its window**, through a pipe on stdin, also when the window crashes.
- **Installed app and `start.bat` keep separate data.** They use different ports and can run side by side.
- **KPIs measured on 2026-12-30:** see `docs/KPI.md`. Time saved, SUS and a real judgement of claim support
  need students (`docs/UJI-PENGGUNA.md`).
- **Python 3.13, not 3.15**, because AI libraries support new versions late.
- **`pypdf` rather than PyMuPDF**, whose AGPL licence complicates distribution.
- **All disk access goes through `backend/app/sandbox.py`.** It refuses drives, system
  folders, network paths and links that lead out of an allowed folder.
- **Documents are read in a separate process** (`backend/app/readers/`) with a 60-second
  limit, because downloaded files may be broken or hostile.
- **Citation places:** PDFs give page numbers, DOCX files give the nearest heading (Word
  stores no page numbers), tables give row numbers.
- **Search model `qwen3-embedding:0.6b`, chat model `qwen3.5:4b`**, both through Ollama.
  The RX 6600 is not on Ollama's official list, but runs both fully through Vulkan
  (chat: about 50 tokens per second).
- **Search index:** Chroma in `data/index`. Results scoring under 0.40 are hidden, so an
  unrelated question gives "not found".
- **Measured on 2026-12-30** with `backend/evals` (23 short, made-up documents): the right
  document in the top 3 for 16 of 16 searches, at most 0.42 s each; 21 of 23 files sorted
  into the right category. For real documents see `docs/KPI.md`.
- **File Manager Agent** only sorts files directly in the open folder, because subfolders
  are an order the user already made. It never overwrites, and undo survives a crash.
- **Manager Agent** (`backend/app/manager.py`) picks an action, then hands over to search
  and answering. The model never talks freely: it writes statements that each name a source
  and quote it. Code checks the quote and the numbers, and the model reviews each claim
  against the text around its quote. What fails is shown as "Perlu dicek", never as fact.
- **Chat answers use the project's documents only.** Approved sources from the internet are
  used by the Writing Agent, not by the chat.
- **Chat also searches by keyword** (BM25), because meaning alone missed exact terms in a
  34-page PDF. Files the model guesses only add to the search; files the user names limit it.
- **Chat measured on 2026-12-30:** 24 of 26 sample questions right, about 5 s each, plus up
  to a minute when the model must first load from the HDD. The review caught 13 of 14 wrong
  claims and kept 12 of 12 right ones, but it was tuned on these claims.
- **Summaries of long documents** read 10 passages spread over the file, and say so.
- **Templates** (`backend/app/library`) are LOXIC.AI's own wording of the common structure,
  compared with real guidelines from UGM, UI, Unand, UIN Malang and Umsida. There is no
  national standard, so each one names its basis and a campus guideline can be imported.
- **Template Agent:** code finds headings (`outline.py`) and compares them; the model only
  matches headings with other names, and those are labelled as its guess. From a guideline
  it may only take over titles and sentences that are literally in the text, and the user
  sees the result before it is used.
- **A "Sistematika Penulisan" that describes the chapters does not count as those
  chapters**, or missing ones would go unnoticed. Found in real theses.
- **Exported files** are downloaded by the browser, so the app still writes nothing into a
  project folder. Guidance has its own Word style; the search index and the check skip it.
- **Structure measured on 2026-12-30:** 39 of 41 headings in made-up drafts right, after one
  prompt change on the same drafts. Three published theses (all partial files) were read
  right after fixes; no complete thesis has been tried. Six real guidelines imported in
  10 to 45 s; most need a few corrections by the user.
- **Research Agent:** `catalogs.py` is, besides `cloud.py`, the only code that uses the internet. It sends search
  words, DOIs and references the user typed, never text from documents, and no email.
  A project starts in "Hanya dokumen lokal", where nothing goes online.
- **The model only writes search words.** Every paper is an entry from Crossref, OpenAlex or
  DOAJ, ranked on this computer and compared with the DOI registry (Crossref, else doi.org).
- **Semantic Scholar is left out**, because it refuses requests without a key. DOAJ takes its
  place and covers many Indonesian journals. SINTA and Garuda have not been looked into.
- **Approval is enforced by the server.** Outside the criteria, retracted, or with a DOI
  problem: only after confirming each objection, which is stored. A DOI that belongs to
  another paper can never be approved.
- **OpenAlex gives about 100 free searches a day** per internet connection without a key, and a
  search uses three. A free key, saved under "Model AI", raises that tenfold.
- **The three source modes:** "Lokal" never uses the internet or papers from it. "Dasar" only
  adds approved papers to a section when fewer than 3 documents discuss it. "Gabungan" mixes both.
- **Research measured on 2026-12-30:** three topics gave 20 fitting papers each, in about 30 s
  (Crossref needs 5 to 9 s per search); a nonsense topic gave none. 13 of 13 sample
  references were judged right, after fixes on the same samples.
- **Writing Agent** (`writing_agent.py`) gets the sources cut into numbered sentences and names
  the one each of its own sentences rests on, so a quote cannot be invented. `claims.py`, shared
  with the chat, then checks it. Sentences without proof stay visible, underlined, and are
  yellow in the Word file.
- **It only drafts sections that rest on literature.** Methods, results, hypotheses and
  conclusions are the student's own data and choices, so those are left empty with a note.
- **Approval is checked again when a draft is shown:** if a source is switched off, retracted or
  no longer allowed by the mode, its sentences are flagged, even if the user confirmed them.
- **Papers are used through their abstract.** For the full text the user saves the PDF in a project
  folder; a file that starts with an approved paper's title gets that paper's details.
- **Citation details of documents** are read by the model, but kept only if they stand literally in the
  text. What is missing shows as "[lengkapi: ...]". Styles: APA 7 and IEEE, written by code, no CSL.
- **"Penelitian Terdahulu" gets one paragraph per study**, grouped by code, because the model mixes them.
- **Writing measured on 2026-12-30** on the made-up documents: 21 of 23 files rightly used or left
  out, Bab 2 with 14 to 24 sentences in 40 to 95 s, 2 or 3 of them flagged. Nothing unsuitable was
  cited. The claim support rate still needs people to judge real drafts.
- **"Mungkin belum dibahas"** is the model's guess and often wrong.
- **Agent Office** (`office.py`): one instruction, which the Manager splits over the agents one after
  the other, with the same functions as the tabs. No LangGraph: the order is fixed code, which is
  easier to test. It pauses when no approved papers exist yet and the project may go online.
- **It never replaces a draft,** and never moves files: both stay behind the user's own click.
- **Live status** goes over a WebSocket (`/office/live`), which checks the page's origin itself,
  because the browser's usual protection does not cover WebSockets.
- **`jobs.py` records every step** with the agent that does it. The last 50 tasks per project are kept.
  Questions asked in the chat are stored there without their text.
- **Cloud AI is off per project** (`ai.py` decides, `cloud.py` sends). The server only accepts a choice
  together with the user's consent, looks the permission up again before every question, and uses only
  the local AI when no project is known. Deleting a key also withdraws the permission of its projects.
- **Services:** Groq (its agreement forbids training on the text; about 100 free requests a day), OpenRouter
  (told to use only providers that do not keep the text) and Gemini (its free plan does train on the
  text, and the screen says so in red). Mistral has no free API any more and Cerebras only a trial, so
  both were left out. Checked on 2026-12-30.
- **Keys** are encrypted with Windows DPAPI (`vault.py`), and the interface only gets the last 4 characters.
- **Many small questions stay local** (one per file or sentence) when Ollama is ready. A draft of Bab 2
  then needs 5 to 7 cloud requests of at most 2,500 tokens each, which fits the free plans.
- **Falling back:** a limit per minute is waited for. When a key, balance or daily limit is the problem, the
  rest of the job uses the local AI, and the history says so.
- **Search always stays local**, because an index made by one model cannot be searched by another.
- **Costs** of Groq and Gemini are estimates from a price list in the code; OpenRouter reports its own.
- **Long tables:** search covers the first 300 rows of each sheet.
- **Not read yet:** scanned pages (no OCR), old `.doc`/`.xls`, and automatic heading
  numbers in Word such as "2.1".
- **The interface is in Indonesian**, for its intended users. Code and docs are in English.
