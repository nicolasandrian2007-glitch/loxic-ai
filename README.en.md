<div align="center">

<img src="frontend/public/favicon.svg" width="72" alt="">

# LOXIC.AI

**Helps students write theses, papers and reports from their own documents,<br>with the evidence shown for every sourced sentence.**

Free. The AI runs on your computer, so your documents don't have to be uploaded anywhere.

### [Download for Windows](https://github.com/nicolasandrian2007-glitch/loxic-ai/releases/latest)

[Features](#what-it-does) · [Install](#install) · [First steps](#first-steps) · [Privacy](#privacy) · [Good to know](#good-to-know) · [Bahasa Indonesia](README.md)

</div>

![A chapter draft in LOXIC.AI. Unproven sentences are underlined in red, and the source quote of the clicked sentence is shown beside it.](docs/images/tulis.png)

A red underline means the sentence is not proven yet. Click any sentence to see the original quote.

The app itself is in Indonesian, so the names below are the ones you see on screen.

## What it does

| In the app | What it is for |
|---|---|
| **Dokumen** (documents) | Search inside your PDF, Word, Excel and CSV files, and tidy a messy folder |
| **Tanya** (ask) | Answers questions from your documents, with the original quote |
| **Sumber** (sources) | Finds papers and checks whether a reference really exists |
| **Template** | Sets up the chapters, also from your university's own guidelines |
| **Tulis** (write) | Drafts a chapter from sources you approved and saves it as Word (APA or IEEE) |
| **Agent Office** | Carries out one instruction, such as "draft chapter 2", from start to finish |

## Install

You need Windows 10 or 11 (64-bit), and internet to download about 4 GB of AI models, once.

1. **Download the app.** Open the [download page](https://github.com/nicolasandrian2007-glitch/loxic-ai/releases/latest) and pick the file ending in `setup.exe` under **Assets**.
2. **Run it.** If Windows warns about an unknown publisher, click **More info**, then **Run anyway**. The warning appears because the app has no paid certificate yet.
3. **Install [Ollama](https://ollama.com/download)**, the free program that runs the AI on your computer.
4. **Get the AI.** In LOXIC.AI, open **Model AI** and click **Unduh model AI**. When it says **Siap dipakai**, you are ready.

## First steps

1. **Create a project.** Enter your title, pick the kind of document and click **Buat proyek**.
2. **Add a folder.** Under **Dokumen**, click **Tambah folder**, then **Baca dokumen**.
3. **Ask something** under **Tanya**.
4. **Choose sources.** Under **Sumber**, search for papers and approve the ones that fit with **Setujui**. Skip this if your own documents are enough.
5. **Make a draft.** Under **Tulis**, pick a chapter and draft it. Check the evidence, rewrite it in your own words, then click **Unduh Word**.

> [!IMPORTANT]
> AI can be wrong, also in sentences without a red underline. Read the source before you cite it, and follow your university's rules on using AI.

## Privacy

- **Your documents stay on your computer.** The app only reads folders you allow.
- **Files are never moved behind your back.** You see the proposal first, and moves can be undone.
- **A paper search sends only keywords** to Crossref, OpenAlex and DOAJ. Checking a reference sends the details of that reference.
- **Online AI is off by default.** If you turn it on for a project, parts of that project's documents are sent to the service you chose.

## Good to know

- **Speed:** it was tested on one computer only (Intel i5-11400F, 16 GB of memory, RX 6600). There, an answer from real articles takes about 15 seconds and a chapter draft about 3 minutes. Without a graphics card it will be slower.
- **What it won't write:** methods, results, hypotheses and conclusions stay yours, because they contain your own data and choices.
- **What it can't read yet:** scanned PDFs and old `.doc` and `.xls` files.
- **Accuracy:** 10 of 11 answers were right in a small test with ten real articles. It has not been tested with students yet. See the [full results](docs/KPI.md).

## Help and development

Found a problem or have an idea? [Open an issue](https://github.com/nicolasandrian2007-glitch/loxic-ai/issues/new) (needs a GitHub account). Issues are public, so leave out private documents and API keys.

To run or change the code, see the [developer guide](docs/DEVELOPMENT.md).
