"""Measure LOXIC.AI on real documents. Needs Ollama running.

    .venv/Scripts/python -m evals.kpi <folder with documents> <labels.json> <folder for the results>

evals/real.json shows what labels look like; write your own for your own documents. The
documents are copied to a temporary folder first and the app gets its own empty database, so
nothing of yours changes. Everything runs on this computer, and that is measured too.

Whether a sentence in a draft is really supported by its source has to be judged by a person:
the results folder gets claims.csv for that, with an empty column "didukung".
"""

import csv
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path


class Network:
    """Every address that this program and the programs it starts connect to."""

    def __init__(self):
        self.seen: set[str] = set()
        self.programs: list[subprocess.Popen] = []
        self.by: dict[str, str] = {}
        self.stop = threading.Event()
        sys.addaudithook(self._hook)
        started = subprocess.Popen.__init__

        def start(program, *args, **kwargs):
            started(program, *args, **kwargs)
            self.programs.append(program)

        subprocess.Popen.__init__ = start
        threading.Thread(target=self._watch, daemon=True).start()

    def _hook(self, event: str, args: tuple) -> None:
        if event == "socket.connect" and isinstance(args[1], tuple):
            self.seen.add(str(args[1][0]))
        elif event == "socket.getaddrinfo" and args[0]:
            self.seen.add(str(args[0]))

    def _watch(self) -> None:
        """Windows' own list, because compiled code does not pass the hook."""
        while not self.stop.wait(0.4):
            # Windows gives the number of a program that ended to the next one, so only those that
            # still run count, before and after the look.
            running = [program for program in list(self.programs) if program.poll() is None]
            table = os.popen("netstat -ano -p tcp").read() + os.popen("netstat -ano -p tcpv6").read()
            ours = {program.pid: "a document reader" for program in running if program.poll() is None} | {os.getpid(): "the app"}
            for line in table.splitlines():
                parts = line.split()
                if len(parts) == 5 and parts[4].isdigit() and int(parts[4]) in ours and parts[3] != "LISTENING":
                    self.seen.add(parts[2].rpartition(":")[0])
                    self.by[parts[2]] = ours[int(parts[4])]

    def outside(self) -> set[str]:
        return {address for address in self.seen if not re.fullmatch(r"127\..*|localhost|\[?::1\]?|0\.0\.0\.0|\[::\]", address)}


class Calls:
    """Every question to the AI: whether the answer had the right form, and how many tokens it took."""

    def __init__(self):
        from app import ai

        self.asked = self.failed = 0
        self.tokens = {True: [0, 0], False: [0, 0]}
        ask, post = ai.ask_json, ai._post
        small_now = False

        def ask_json(instructions, question, answer_format, max_tokens=400, small=False):
            nonlocal small_now
            self.asked, small_now = self.asked + 1, small
            try:
                return ask(instructions, question, answer_format, max_tokens, small)
            except Exception:
                self.failed += 1
                raise

        def counted(path, body):
            answer = post(path, body)
            if path == "/api/chat" and body["messages"]:
                self.tokens[small_now][0] += answer.get("prompt_eval_count", 0)
                self.tokens[small_now][1] += answer.get("eval_count", 0)
            return answer

        ai.ask_json, ai._post = ask_json, counted


def main() -> None:
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    documents, labels, results = Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text(encoding="utf-8")), Path(sys.argv[3])
    sys.stdout.reconfigure(encoding="utf-8")
    results.mkdir(parents=True, exist_ok=True)
    network = Network()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        os.environ["LOXIC_DATA_DIR"] = str(Path(temporary) / "data")
        folder = Path(temporary).resolve() / "dokumen"
        shutil.copytree(documents, folder)
        measure(labels, folder, results, network)


def measure(labels: dict, folder: Path, results: Path, network: Network) -> None:
    from app import chat, file_manager, index, jobs, manager, templates, writing
    from app.db import connect
    from app.jobs import Job

    calls = Calls()
    with connect() as db:
        project = db.execute("INSERT INTO projects (name, doc_type) VALUES (:name, :doc_type)", labels["project"]).lastrowid
        db.execute("INSERT INTO folders (project_id, path) VALUES (?, ?)", (project, str(folder)))

    began = time.perf_counter()
    index.update(project, Job())
    print(f"reading: {len(list(folder.iterdir()))} documents in {time.perf_counter() - began:.0f} s")

    names = sorted(labels["categories"])
    file_manager._propose(project, str(folder), "", names, Job())
    items = {item["source"]: item for item in file_manager.list_plans(project)[0]["items"]}
    right = 0
    for name in names:
        ok = items[name]["category"] in labels["categories"][name]
        right += ok
        print(f"  {'ok  ' if ok else 'MISS'} {name}: {items[name]['category']} / {items[name]['topic']}")
    print(f"KPI files sorted right: {right}/{len(names)}")
    print(f"KPI addresses outside this computer while sorting: {sorted(network.outside()) or 'none'}")

    right, times = 0, []
    for case in labels["searches"]:
        began = time.perf_counter()
        found = index.search(project, case["question"])
        times.append(time.perf_counter() - began)
        top = list(dict.fromkeys(result["path"] for result in found))[:3]
        ok = case["expected"] in top
        right += ok
        print(f"  {'ok  ' if ok else 'MISS'} {case['question']} -> {top}")
    print(f"KPI search, in the top 3: {right}/{len(times)}, slowest {max(times):.2f} s")

    right, times = 0, []
    for case in labels["chat"]:
        chat.clear(project)
        began = time.perf_counter()
        with connect() as db:
            message = manager.add_question(db, project, case["ask"])
        manager.reply(project, message, case["ask"], Job())
        times.append(time.perf_counter() - began)
        answer = chat.show(project).messages[-1]
        said = " ".join(part.text for part in answer.statements if not part.problem) or answer.text
        ok = answer.kind == "not_found" if case["says"] is None else bool(re.search(case["says"], said))
        right += ok
        print(f"  {'ok  ' if ok else 'MISS'} {times[-1]:.1f} s {case['ask']} -> {said[:220]}")
    print(f"KPI chat: {right}/{len(times)} right, {sum(times) / len(times):.1f} s on average, slowest {max(times):.1f} s")

    def wait() -> float:
        began = time.perf_counter()
        while jobs.get("writing", project).running:
            time.sleep(0.2)
        print(f"  error: {jobs.get('writing', project).error}")
        return time.perf_counter() - began

    calls.tokens = {True: [0, 0], False: [0, 0]}
    templates.choose(project, templates.Choice(key=labels["project"]["doc_type"]))
    chapter = next(c for c in writing.show(project).chapters if c.title == labels["chapter"])
    writing.write(project, writing.NewDraft(chapter=chapter.position, document=labels["project"]["name"]))
    seconds = wait()
    shown = writing.show(project)
    for document in shown.documents:
        print(f"  {document.path}: used {document.use}, {document.authors} {document.year} {document.title!r}")
    draft = shown.drafts[0]
    sources = {source.number: source for source in draft.sources}
    with open(results / "claims.csv", "w", newline="", encoding="utf-8-sig") as file:
        rows = csv.writer(file, delimiter=";")
        rows.writerow(["bagian", "kalimat", "sumber", "kutipan", "tanda LOXIC", "didukung (ya/tidak)"])
        for section in draft.sections:
            for sentence in (sentence for paragraph in section.paragraphs for sentence in paragraph):
                source = sources.get(sentence.source)
                rows.writerow([section.title, sentence.text, source.title if source else "", sentence.quote, sentence.problem or "", ""])
    print(f"draft: {draft.sentences} sentences in {seconds:.0f} s, {draft.open} flagged; judge them in {results / 'claims.csv'}")

    wanted = [part.title for part in chapter.sections]
    present = [section.title for section in draft.sections]
    print(f"KPI sections of the template in the draft: {sum(title in present for title in wanted)}/{len(wanted)}")
    print(f"KPI AI answers in the right form: {calls.asked - calls.failed}/{calls.asked}")
    # Reading costs less than writing; 1 to 2.2 as with the largest model offered through Groq.
    price = {small: read + 2.2 * written for small, (read, written) in calls.tokens.items()}
    print(f"KPI cost of the draft with online AI: {100 * price[True] / sum(price.values()):.0f}% less than sending every question "
          f"(tokens kept here {calls.tokens[True]}, sent {calls.tokens[False]})")
    print(f"KPI addresses outside this computer in the whole run: {sorted(network.outside()) or 'none'}")
    for address, program in network.by.items():
        if address.rpartition(":")[0] in network.outside():
            print(f"  {address} by {program}")
    network.stop.set()


if __name__ == "__main__":
    main()
