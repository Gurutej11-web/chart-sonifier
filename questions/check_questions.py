"""Runs the invented questions through qa.py and sorts the results.

    python questions/check_questions.py

The invented answers come from another AI, so they can be wrong too. A disagreement
means someone should look, not that qa.py is wrong.
"""

import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "backend"))

from pydantic import ValidationError  # noqa: E402

from qa import HELP, NO_REASONS, answer_question  # noqa: E402
from schema import ChartData  # noqa: E402

NUMBER = re.compile(r"-?\d[\d,]*\.?\d*")
REPORT = HERE / "report.md"


def numbers(text: str) -> list[float]:
    found = []
    for match in NUMBER.findall(text):
        try:
            found.append(float(match.replace(",", "").rstrip(".")))
        except ValueError:
            pass
    return found


def same_numbers(expected: str, answer: str) -> bool:
    """Every number in the invented answer is also in ours, give or take rounding."""
    ours = numbers(answer)
    return all(any(abs(a - b) <= max(0.06, abs(b) * 0.01) for a in ours) for b in numbers(expected))


def read_row(row: dict):
    """The chart and question from a row, or None if it doesn't follow the format."""
    prompt = row.get("enhanced_prompt") or row.get("prompt") or ""
    chart = re.search(r"CHART:\s*(\{.*\})\s*QUESTION:\s*(.+)", prompt, re.S)
    if not chart:
        return None
    try:
        data = ChartData.model_validate(json.loads(chart.group(1)))
    except (ValueError, ValidationError):
        return None
    expected = row.get("enhanced_completion") or row.get("completion") or ""
    return data, chart.group(2).strip(), expected.strip()


def sort_row(answer: str, expected: str) -> str:
    cant = re.search(r"(?i)can.?t|cannot|doesn.?t (show|say|tell)|not (shown|possible)", expected)
    if answer == HELP:
        return "not understood"
    if answer == NO_REASONS:
        return "agrees" if cant else "said it can't answer"
    if cant:
        return "answered something the chart can't say"
    return "agrees" if same_numbers(expected, answer) else "different numbers"


def main() -> None:
    lines = (HERE / "questions.jsonl").read_text("utf-8").splitlines()
    results = {}
    broken = 0
    for line in lines:
        row = read_row(json.loads(line)) if line.strip() else None
        if row is None:
            broken += bool(line.strip())
            continue
        chart, question, expected = row
        answer = answer_question(chart, question)
        results.setdefault(sort_row(answer, expected), []).append((chart, question, expected, answer))

    counts = Counter({kind: len(rows) for kind, rows in results.items()})
    total = sum(counts.values())
    print(f"{total} questions checked, {broken} rows skipped because they didn't follow the format.")
    for kind, count in counts.most_common():
        print(f"  {kind}: {count} ({count / total:.0%})")

    with REPORT.open("w", encoding="utf-8") as report:
        for kind, rows in results.items():
            if kind == "agrees":
                continue
            report.write(f"## {kind} ({len(rows)})\n\n")
            for chart, question, expected, answer in rows:
                report.write(f"- **{question}** ({chart.title or chart.chart_type})\n")
                report.write(f"  - invented answer: {expected}\n  - qa.py: {answer}\n")
            report.write("\n")
    print(f"The ones to look at are in {REPORT}")


if __name__ == "__main__":
    main()
