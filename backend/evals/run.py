"""Measure the real local models on labelled documents. Needs Ollama running.

    .venv/Scripts/python -m evals.run            everything
    .venv/Scripts/python -m evals.run search     only the search model
    .venv/Scripts/python -m evals.run sorting    only sorting files
    .venv/Scripts/python -m evals.run chat       only questions and answers
    .venv/Scripts/python -m evals.run review     only the check that catches wrong claims
    .venv/Scripts/python -m evals.run structure  only recognising renamed chapters in a draft
    .venv/Scripts/python -m evals.run research   finding papers and checking references (needs internet)
    .venv/Scripts/python -m evals.run writing    reading citation details and drafting Bab 2

Uses its own temporary database. The documents are short and made up, so the numbers
show whether a model or prompt change helps, not how real theses will do.
"""

import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path


def main() -> None:
    parts = sys.argv[1:] or ["search", "sorting", "chat", "review", "structure", "research", "writing"]
    if not set(parts) <= {"search", "sorting", "chat", "review", "structure", "research", "writing"}:
        sys.exit(__doc__)
    sys.stdout.reconfigure(encoding="utf-8")
    data = json.loads((Path(__file__).parent / "samples.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        os.environ["LOXIC_DATA_DIR"] = str(Path(temporary) / "data")
        folder = Path(temporary).resolve() / "dokumen"
        project = prepare(data, folder)
        if "search" in parts:
            measure_search(data, project)
        if "sorting" in parts:
            measure_sorting(data, project, folder)
        if "chat" in parts:
            measure_chat(data, project)
        if "review" in parts:
            measure_review(data)
        if "structure" in parts:
            measure_structure(data)
        if "research" in parts:
            measure_research(data)
        if "writing" in parts:
            measure_writing(data, project)


def prepare(data: dict, folder: Path) -> int:
    import docx

    from app.db import connect

    folder.mkdir()
    for document in data["documents"]:
        if document["name"].endswith(".csv"):
            (folder / document["name"]).write_text(document["text"], encoding="utf-8")
        else:
            file = docx.Document()
            file.add_paragraph(document["text"])
            file.save(folder / document["name"])
    with connect() as db:
        project = db.execute(
            "INSERT INTO projects (name, doc_type) VALUES (:name, :doc_type)", data["project"]
        ).lastrowid
        db.execute("INSERT INTO folders (project_id, path) VALUES (?, ?)", (project, str(folder)))
    return project


def measure_search(data: dict, project: int) -> None:
    from app import index
    from app.jobs import Job

    began = time.perf_counter()
    index.update(project, Job())
    print(f"reading: {time.perf_counter() - began:.1f} s for {len(data['documents'])} documents")

    found, scores, times = 0, [], []
    for case in data["searches"]:
        began = time.perf_counter()
        results = index.search(project, case["question"], min_score=0)
        times.append(time.perf_counter() - began)
        top = list(dict.fromkeys(result["path"] for result in results))[:3]
        rank = top.index(case["expected"]) + 1 if case["expected"] in top else None
        found += rank is not None
        scores.append(results[0]["score"] if results else 0)
        print(f"  {'ok  ' if rank else 'MISS'} {scores[-1]:.2f} {case['question']} -> {top}")
    print(f"search: {found}/{len(data['searches'])} in the top 3, slowest {max(times):.2f} s")
    print(f"best scores: answerable {min(scores):.2f} to {max(scores):.2f}")
    print(f"the app hides scores under {index.MIN_SCORE:.2f}")
    for question in data["unanswerable"]:
        results = index.search(project, question, min_score=0)
        print(f"  unanswerable: {results[0]['score'] if results else 0:.2f} {question}")


def measure_sorting(data: dict, project: int, folder: Path) -> None:
    from app import file_manager
    from app.jobs import Job

    names = [document["name"] for document in data["documents"]]
    began = time.perf_counter()
    file_manager._propose(project, str(folder), "", names, Job())
    items = {item["source"]: item for item in file_manager.list_plans(project)[0]["items"]}
    right = 0
    for document in data["documents"]:
        item = items[document["name"]]
        ok = item["category"] == document["category"]
        right += ok
        print(f"  {'ok  ' if ok else 'MISS'} {document['name']}: {item['category']} / {item['topic']} / "
              f"{item['relevance']} / {item['reason']}")
    print(f"sorting: {right}/{len(names)} right in {time.perf_counter() - began:.1f} s")


def measure_chat(data: dict, project: int) -> None:
    from app import chat, index, manager
    from app.db import connect
    from app.jobs import Job

    def ask(text: str) -> chat.Message:
        with connect() as db:
            message = manager.add_question(db, project, text)
        manager.reply(project, message, text, Job())
        return chat.show(project).messages[-1]

    index.update(project, Job())
    right, flagged, statements, times = 0, 0, 0, []
    for case in data["chat"]:
        chat.clear(project)
        if "after" in case:
            ask(case["after"])
        began = time.perf_counter()
        answer = ask(case["ask"])
        times.append(time.perf_counter() - began)
        said = " ".join([answer.text, *(part.text for part in answer.statements)])
        cited = [source.path for source in answer.sources]
        kind = case.get("kind", "answer" if "source" in case else "text")
        # A wrong answer that is marked as doubtful does not mislead the user.
        doubted = bool(answer.statements) and all(part.problem for part in answer.statements)
        ok = (answer.kind == kind or (kind == "not_found" and doubted)) and re.search(case.get("says", ""), said) is not None
        ok = ok and ("source" not in case or case["source"] in cited)
        right += ok
        statements += len(answer.statements)
        flagged += sum(part.problem is not None for part in answer.statements)
        print(f"  {'ok  ' if ok else 'MISS'} {times[-1]:.1f} s {case['ask']}")
        print(f"         {answer.kind} {cited}: {said[:300]!r}")
        if kind != "not_found" and doubted:
            print("         a right answer was doubted")
        for part in answer.statements:
            if part.problem:
                print(f"         flagged ({part.problem}): {part.quote!r}")
    print(f"chat: {right}/{len(data['chat'])} right, {flagged} of {statements} statements flagged, "
          f"{sum(times) / len(times):.1f} s on average, slowest {max(times):.1f} s")


def measure_review(data: dict) -> None:
    from app import claims

    texts = {document["name"]: document["text"] for document in data["documents"]}
    caught, kept, wrong = 0, 0, sum(not case["supported"] for case in data["review"])
    for case in data["review"]:
        statement = {"text": case["claim"], "source": 1, "quote": "", "problem": None}
        claims.review([statement], [{"path": case["source"], "text": texts[case["source"]]}])
        ok = (statement["problem"] is None) == case["supported"]
        caught += ok and not case["supported"]
        kept += ok and case["supported"]
        print(f"  {'ok  ' if ok else 'MISS'} {'right' if case['supported'] else 'wrong'} claim: {case['claim']}")
    print(f"review: {caught}/{wrong} wrong claims caught, {kept}/{len(data['review']) - wrong} right claims kept")


def measure_structure(data: dict) -> None:
    from app import ai, template_agent
    from app.outline import Heading

    ai.require_ready(ai.CHAT_MODEL)
    right, total, false_matches, missed = 0, 0, 0, 0
    began = time.perf_counter()
    for draft in data["drafts"]:
        headings = [Heading(title, level, n, words=50) for n, (title, level, _) in enumerate(draft["headings"])]
        result = template_agent.compare(template_agent.library()[draft["template"]]["sections"], headings)
        got: dict[int, list[str]] = {}
        for item in result["items"]:
            if item["found"]:
                got.setdefault(item["found"]["start"], []).append(item["title"])
        for n, (title, _, wanted) in enumerate(draft["headings"]):
            total += 1
            if (wanted in got.get(n, [])) if wanted else n not in got:
                right += 1
                continue
            false_matches += n in got
            missed += n not in got
            print(f"  {title}: wanted {wanted}, got {got.get(n)}")
    seconds = (time.perf_counter() - began) / len(data["drafts"])
    print(f"structure: {right}/{total} headings right, {false_matches} wrongly matched, {missed} missed, {seconds:.1f} s per draft")


def measure_research(data: dict) -> None:
    from app import research_agent
    from app.jobs import Job

    for case in data["topics"]:
        began = time.perf_counter()
        result = research_agent.find(case["topic"], Job())
        papers = result["records"]
        fitting = sum(bool(case["about"] and re.search(case["about"], paper["title"])) for paper in papers)
        checks = [paper["check"] for paper in papers]
        print(f"  {time.perf_counter() - began:.0f} s {case['topic']}: {len(papers)} papers, {fitting} with a fitting title, "
              f"{ {check: checks.count(check) for check in set(checks)} } {result['queries']} {result['problems']}")
    began = time.perf_counter()
    items = research_agent.check([case["text"] for case in data["references"]], Job())["items"]
    right = 0
    for case, item in zip(data["references"], items, strict=True):
        right += item["status"] == case["status"]
        if item["status"] != case["status"]:
            print(f"  MISS wanted {case['status']}, got {item['status']} {item['differences']}: {case['text'][:90]}")
    print(f"research: {right}/{len(items)} references judged right in {time.perf_counter() - began:.0f} s")


def measure_writing(data: dict, project: int) -> None:
    """Counts what code can count. Whether each sentence is right has to be read by a person."""
    from app import index, jobs, templates, writing
    from app.jobs import Job

    def wait() -> float:
        began = time.perf_counter()
        while jobs.get("writing", project).running:
            time.sleep(0.2)
        if error := jobs.get("writing", project).error:
            print(f"  error: {error}")
        return time.perf_counter() - began

    index.update(project, Job())
    writing.read_documents(project)
    seconds = wait()
    kinds = {document["name"]: document["category"] in ("teori", "penelitian") for document in data["documents"]}
    documents = writing.show(project).documents
    wrong = [document.path for document in documents if document.use != kinds[document.path]]
    print(f"citation details: {len(documents) - len(wrong)}/{len(documents)} rightly used or left out in {seconds:.0f} s, wrong: {wrong}")
    for document in documents:
        if document.use:
            print(f"  {document.path}: {document.authors} {document.year} {document.title!r}")

    templates.choose(project, templates.Choice(key="skripsi"))
    chapter = next(c for c in writing.show(project).chapters if c.title == "Tinjauan Pustaka")
    writing.write(project, writing.NewDraft(chapter=chapter.position, document=data["project"]["name"]))
    seconds = wait()
    draft = writing.show(project).drafts[0]
    names = {source.number: source.place.path for source in draft.sources}
    for section in draft.sections:
        print(f"  {'#' * section.level} {section.title} ({section.state}) missing: {section.missing}")
        for sentence in (sentence for paragraph in section.paragraphs for sentence in paragraph):
            print(f"    {(sentence.problem or 'ok'):9} {sentence.text} [{names.get(sentence.source, '-')}] {sentence.notes}")
            print(f"              {sentence.quote!r}")
    stray = sorted({name for name in names.values() if not kinds[name]})
    print(f"writing: {draft.sentences} sentences in {seconds:.0f} s, {draft.open} flagged, "
          f"{len(set(names.values()))} documents cited, cited but unsuitable: {stray}")


if __name__ == "__main__":
    main()
