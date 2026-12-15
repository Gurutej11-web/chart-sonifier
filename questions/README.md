# Practice questions

`questions.jsonl` has 1,000 questions that students might ask about a chart, made with
[Adaption](https://adaptionlabs.ai) (`make_questions.py`, about 100 credits). Each row is
a small made-up chart in the same format Gemini returns, a question in a student's own
words (typos and all, like "wich month had the most rain?"), and an answer.

I used them as a test set for the question answering in `backend/qa.py`, which has no AI
in it. They showed me kinds of questions I hadn't thought of: two questions in one,
"rank them", "y did it drop", "Ds" for the letter grade D, "room a and b".

## How I measured it

`check_questions.py` runs every question and compares the numbers in the two answers. That
finds problems quickly, but it's a rough measure: Adaption's answers are sometimes wrong
themselves, and two right answers can use different numbers. So I also graded by hand,
checking each answer against the chart's data.

| Questions graded by hand | Fully right before | Fully right after | Wrong after |
| --- | --- | --- | --- |
| 60 I looked at while fixing | 27 | 45 | 7 |
| 50 I hadn't seen | 27 | 32 | 11 |

The second row is the honest one. The rest of those 50 were partly right, like answering
one half of a two-part question. It still can't do math the chart doesn't show ("how many
kids got a D if there are 200 students?") or questions that need reasoning about the
shape ("when did the trolley stop?"), and it says so instead of guessing.

```bash
python questions/check_questions.py   # writes report.md with the disagreements
```
