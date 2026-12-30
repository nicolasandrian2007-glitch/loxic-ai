"""Measure the real local models on labelled documents. Needs Ollama running.

    .venv/Scripts/python -m evals.run            both parts
    .venv/Scripts/python -m evals.run search     only the search model
    .venv/Scripts/python -m evals.run sorting    only the chat model

Uses its own temporary database. The documents are short and made up, so the numbers
show whether a model or prompt change helps, not how real theses will do.
"""

import json
import os
import sys
import tempfile
import time
from pathlib import Path


def main() -> None:
    parts = sys.argv[1:] or ["search", "sorting"]
    if not set(parts) <= {"search", "sorting"}:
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


if __name__ == "__main__":
    main()
