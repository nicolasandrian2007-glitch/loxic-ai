# KPI results

Measured on 2026-12-30 on the development PC (i5-11400F, 16 GB, RX 6600) with the local models.
The targets are those of the proposal (section 7.2).

"Real" means ten open-access Indonesian journal articles found through DOAJ, all about games and
learning (`backend/evals/real.json`). "Made-up" means the 23 short documents in
`backend/evals/samples.json`, on which the prompts were developed.

| KPI | Target | Result | Reached |
|---|---|---|---|
| Files sorted right | 85% | Made-up 21 of 23 (91%). Real 10 of 10, but these were all of one kind | Yes |
| Search, right document in the top 3 | 85% | Made-up 16 of 16. Real 17 of 19 (89%) | Yes |
| Reference validity | 95% | 60 of 60 papers found for three topics matched the DOI registry | Yes, without the manual sample |
| Claim support | 90% | Real: 20 of 21 sentences shown as proven (95%), **judged by the AI assistant that built the app** | Not settled: one draft, and people must judge |
| Source restriction | 100% | Enforced by the server; automatic tests found no way around it | Yes, in tests |
| Template compliance | 85% | 4 of 4 sections of the chapter present in the draft | Yes, for one chapter |
| AI answers in the right form | 90% | Real: 110 of 110 | Yes |
| Speed: local search | under 3 s | Slowest 0.43 s | Yes |
| Speed: first response in the chat | under 5 s | The first status appears within 0.1 s. A complete, checked answer takes 4.7 s on short documents and **15 s on real articles** (slowest 28 s) | Only for the status |
| Cost per task with online AI | 30% less | 72% less for a chapter draft than sending every question online | Yes |
| Local documents sent to the internet | 0% | No connection outside this computer while reading, sorting, searching, answering and drafting | Yes |
| Time saved | 40% | Needs students | Not measured |
| SUS / satisfaction | 75 / 4 of 5 | Needs students | Not measured |

`docs/UJI-PENGGUNA.md` has the tasks and questionnaire for the last two, and for claim support.

## Good to know

- **Chat on real articles:** 10 of 11 right. The miss said that it was not sure, and both questions
  without an answer in the documents got "not found".
- **Why it takes 15 s:** the graphics card needs about 7 s to read 3,600 tokens of article text and
  4 s to write the answer. Less text would be faster but miss more. Groq answers the same way in 3 to 5 s.
- **A draft on real articles:** 27 sentences in about 190 s, 6 flagged. One sentence that was not flagged
  used only a title from an article's reference list, which is a weak source for a claim.
- **Found by using real articles:** journals print a university's number behind each name ("Hidayati1*"),
  so authors were missing or, worse, one of four was left out. Fixed: a name is matched without its number,
  and if any name cannot be proven the whole list is left for the user to fill in.
- **The network check** first showed two addresses of GitHub. They belonged to a download that ran at the
  same time and had got the number of a program that had ended. After fixing the check: none.

- **Checking 13 references** gave 10 right and 3 "not checked", because the day's free OpenAlex searches were
  used up. Those three are invented, and the app does not call a reference invented while a catalogue is
  silent. With all catalogues it was 13 of 13 earlier the same day.

## Measure again

```powershell
cd backend
.\.venv\Scripts\python -m evals.run                                       # made-up documents
.\.venv\Scripts\python -m evals.kpi <folder> evals\real.json <results>    # real documents
```

Write your own labels file, like `evals/real.json`, to measure your own documents. They stay on your PC.
