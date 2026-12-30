<div align="center">

<img src="frontend/public/favicon.svg" width="72" alt="">

# LOXIC.AI

**Helps you write your thesis, papers and reports from your own documents.<br>You can check the proof behind every sentence that uses a source.**

It's free, and the AI runs on your own computer, so you don't have to upload your documents anywhere.

### [Download for Windows](https://github.com/nicolasandrian2007-glitch/loxic-ai/releases/latest)

[What it does](#what-it-does) · [Install](#install) · [Get started](#get-started) · [Privacy](#privacy) · [Questions](#questions) · [Bahasa Indonesia](README.md)

</div>

![A chapter draft in LOXIC.AI. Unproven sentences are underlined in red, and the source quote of the clicked sentence is shown beside it.](docs/images/tulis.png)

A red underline means that sentence isn't proven yet. Click it to see the original quote from the source.

The app itself is in Indonesian. The menu and button names below are the ones you'll see on screen, with a translation.

## What it does

| Menu | What it's for |
|---|---|
| **Dokumen** (documents) | Search inside your PDF, Word, Excel and CSV files, and clean up a messy folder |
| **Tanya** (ask) | Ask anything about your documents and get answers with the original quote |
| **Sumber** (sources) | Find papers and check whether a reference really exists |
| **Template** | Set up your chapters, even from your university's own guidelines |
| **Tulis** (write) | Draft a chapter from sources you approved, then save it as Word (APA or IEEE) |
| **Agent Office** | Give one instruction, like "draft chapter 2", and the AI splits up the work |

It works for theses, research proposals, papers, journal articles, lab reports and project reports.

<details>
<summary><b>See what it looks like</b></summary>

**Tanya (ask).** You can see the original sentence right under the answer.

![The Tanya screen: an answer with its original quote and the document name](docs/images/tanya.png)

**Sumber (sources).** You choose which papers to use and which to skip.

![The Sumber screen: three journal articles with checked DOIs and buttons to approve or reject them](docs/images/sumber.png)

**Agent Office.** See who's doing what, and what's waiting for you.

![Agent Office: five agents with their tasks, and two things waiting for the user's decision](docs/images/agent-office.png)

</details>

## Install

You need Windows 10 or 11 (64-bit) and internet to download about 4 GB of AI models. You only do this once.

1. **Download the app.** Open the [download page](https://github.com/nicolasandrian2007-glitch/loxic-ai/releases/latest) and pick the file ending in `setup.exe` under **Assets**.
2. **Open the file.** If Windows says it doesn't know the publisher, click **More info**, then **Run anyway**. You get this warning because the app doesn't have a certificate yet, and those cost money.
3. **Install [Ollama](https://ollama.com/download)**, the free program that runs the AI on your computer.
4. **Download the AI.** In LOXIC.AI, open **Model AI** and click **Unduh model AI** (download AI model). Once it says **Siap dipakai** (ready to use), you're all set.

## Get started

1. **Create a project.** Type your title, pick what you're writing, and click **Buat proyek** (create project).
2. **Add a folder.** In **Dokumen**, click **Tambah folder** (add folder), then **Baca dokumen** (read documents).
3. **Try a question.** In **Tanya**, type something like "Which methods did earlier studies use?"
4. **Pick your sources.** In **Sumber**, search for papers and click **Setujui** (approve) on the ones that fit. Already have enough documents? Skip this.
5. **Make a draft.** In **Tulis**, pick a chapter and click **Susun draf** (make draft). Check the proof, rewrite it in your own words, then click **Unduh Word** (download Word).

> [!IMPORTANT]
> AI can get things wrong, even in sentences without a red underline. Read the source before you cite it, and follow your university's rules on using AI.

## Privacy

- **Your documents stay on your computer.** The app only reads folders you allow.
- **It never moves files behind your back.** You see the plan first, and you can undo it if you change your mind.
- **When you search for papers, only the keywords are sent** to Crossref, OpenAlex and DOAJ. When you check a reference, only that reference's details are sent.
- **Online AI is off from the start.** If you turn it on for a project, parts of that project's documents are sent to the service you picked.

## Questions

<details>
<summary><b>Is it really free?</b></summary>

Yes. The app, Ollama and the AI models are all free. No account, no subscription.
</details>

<details>
<summary><b>Does it work offline?</b></summary>

Yes, once the AI models are downloaded. You only need internet to find papers, check references and use online AI.
</details>

<details>
<summary><b>Can my laptop handle it?</b></summary>

Honestly, it's only been tested on one computer: an Intel i5-11400F with 16 GB of RAM and an RX 6600 graphics card. There, answers from real journal articles take about 15 seconds and a chapter draft about 3 minutes. Without a graphics card, it'll be slower.

Too slow? You can use online AI with a free API key from Groq, OpenRouter or Google Gemini. Just read [Privacy](#privacy) first.
</details>

<details>
<summary><b>Can it write my whole thesis?</b></summary>

No. It only drafts the parts that come from literature. You still write the methods, results, hypotheses and conclusions yourself, because those are your data and your decisions.
</details>

<details>
<summary><b>Why can't it read my PDF?</b></summary>

It's probably a scan, so the pages are really pictures. The app can't read those yet, and the same goes for old `.doc` and `.xls` files. If it's an old file, save it again as `.docx` or `.xlsx`.
</details>

<details>
<summary><b>How accurate is it?</b></summary>

In a test with ten Indonesian journal articles, 10 out of 11 answers were right. That's still a small test, and students haven't tried it yet. The [full results](docs/KPI.md) include the targets it hasn't reached.
</details>

## Need help?

Something broken, or got an idea? [Write it here](https://github.com/nicolasandrian2007-glitch/loxic-ai/issues/new) (you need a GitHub account). Just say what you were doing and what happened. Anyone can read that page, so leave out private documents and API keys.

## For developers

Want to run or change the code? Read the [developer guide](docs/DEVELOPMENT.md). It's built with Python (FastAPI), React and Tauri.
