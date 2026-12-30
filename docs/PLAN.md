# Build plan

One part at a time. A part is finished when its "done when" test passes.

| # | Part | Done when you can... | Status |
|---|---|---|---|
| 1 | Setup and skeleton | Open the app and see the frontend talking to the backend | Done |
| 2 | Projects and safe folders | Create a project, allow a folder, browse only that folder | Done |
| 3 | Document reading | Open PDF, DOCX, CSV, XLSX and see text, with page numbers where available | Done |
| 4 | Local AI and search | Search documents by meaning with the internet off | Done |
| 5 | File Manager Agent | Have files sorted by type and topic, approve them, undo any move | Done |
| 6 | Manager Agent and chat | Ask about documents and get an answer citing file and page | Next |
| 7 | Template Agent | Pick a template, check a draft's structure, export to DOCX | |
| 8 | Research Agent | Find real papers, verify DOIs, approve or reject sources | |
| 9 | Writing Agent | Get a cited Bab 2 draft with unsupported claims flagged | |
| 10 | Agent Office screen | Watch the agents work live | |
| 11 | Optional cloud AI | Add an API key, choose models, see costs, fall back to local | |
| 12 | Testing and installer | Measure the KPIs and install it as a Windows app | |

**UI redesign:** after Part 10, once the important features work, run the `unslop` skill
over the whole interface so it does not look AI-generated. Until then, keep the UI plain.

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
- **Tauri comes in Part 12**, because its build tools take several GB. Until then the
  app runs in the browser.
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
  into the right category. Real documents still have to be measured in Part 12.
- **File Manager Agent** only sorts files directly in the open folder, because subfolders
  are an order the user already made. It never overwrites, and undo survives a crash.
- **Long tables:** search covers the first 300 rows of each sheet.
- **Not read yet:** scanned pages (no OCR), old `.doc`/`.xls`, and automatic heading
  numbers in Word such as "2.1".
- **The interface is in Indonesian**, for its intended users. Code and docs are in English.
