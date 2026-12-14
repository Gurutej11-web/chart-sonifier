"""Answers questions about a chart, like "When was it highest?".

No AI in this file. It looks for words it knows in the question, then works the
answer out from the chart's data. If it doesn't understand, it says so. A wrong
guess would be worse than no answer.

A question is understood in three steps:
  1. Which part of the chart? ("after 2020", "in March", "for Solar")
  2. What about it? ("highest", "average", "above 50")
  3. Work it out and say it, using the same wording as the summary.
"""

import re
from statistics import mean
from typing import NamedTuple, Optional

from describe import (
    LOW_CONFIDENCE,
    chart_stats,
    describe_series,
    introduce,
    is_ordered,
    join,
    say_number,
    say_place,
    say_value,
    say_x,
)
from schema import ChartData, Point, Series, XValue

HELP = (
    "I didn't understand that question. Try asking when it was highest, what the"
    " average is, or what happened after a certain point."
)
NO_REASONS = "I can only tell you what's in the chart, not why it happened or what comes next."
MOST_LISTED = 6  # more than this is too much to listen to

MONTHS = (
    "january february march april may june july august september october november december"
).split()
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
# "jan" and "sept" -> "january" and "september"
FULL_NAMES = {name[:3]: name for name in MONTHS + DAYS} | {
    "sept": "september", "tues": "tuesday", "thur": "thursday", "thurs": "thursday",
}  # fmt: skip
NUMBER_WORDS = {
    word: i
    for i, word in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve thirteen"
        " fourteen fifteen sixteen seventeen eighteen nineteen".split()
    )
}
TENS = {
    word: i * 10
    for i, word in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)
}
ORDINALS = {"second": 2, "2nd": 2, "third": 3, "3rd": 3, "fourth": 4, "4th": 4}
SCALES = {"thousand": 1e3, "k": 1e3, "million": 1e6, "billion": 1e9, "trillion": 1e12}

NUMBER = r"(-?\d+(?:\.\d+)?)"
HIGH = r"\b(high|higher|highest|max|maximum|peak|peaks|peaked|most|largest|biggest|greatest|best|top|tallest|hottest|warmest)\b|\bhow (hot|warm|high|tall|big|large)\b.*\bget"
LOW = r"\b(low|lower|lowest|min|minimum|least|smallest|fewest|bottom|worst|shortest|coldest|coolest)\b|\bhow (cold|low|small|short)\b.*\bget"
UP = r"\b(increas\w*|grow|grows|grew|growth|rise|rises|rose|rising|gain\w*|climb\w*|jump\w*|go up|goes up|went up|going up)\b"
DOWN = r"\b(dip|dips|dipped|decreas\w*|declin\w*|drop\w*|fall|falls|fell|falling|shrink|shrank|lose|lost|go down|goes down|went down|going down)\b"
ABOVE = r"\b(?:above|over|more than|higher than|greater than|bigger than|at least|exceed\w*)"
BELOW = r"\b(?:below|under|less than|lower than|fewer than|smaller than|at most)"
DIFFERENCE = r"\b(compar\w*|differen\w*|than|versus|vs|gap)\b"
CROSS = r"\b(beat|beats|pass|passes|passed|overtake|overtakes|overtook|cross|crosses|crossed|meet|surpass\w*|catch up|caught up)\b"
EXTREMES = "top|bottom|highest|lowest|biggest|smallest|largest|best|worst|most|least"
# "taller", "warmer", "better": comparing without naming a place
COMPARING = r"\b(higher|lower|taller|shorter|bigger|smaller|larger|greater|longer|better|worse|warmer|hotter|colder|cooler|faster|slower|more|less|fewer|ahead)\b"


class Place(NamedTuple):
    """A spot on the chart that the question named."""

    x: XValue
    start: int  # where it is in the question
    end: int


def has(pattern: str, text: str) -> bool:
    return re.search(pattern, text) is not None


def tidy(text: str) -> str:
    """Put text in one plain form, so the question and the labels can be compared."""
    text = text.lower().replace("’", "'").replace("−", "-")
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)  # 42,000 -> 42000
    text = re.sub(r"[$€£]", "", text)
    text = re.sub(r"[^\w\s.'-]|(?<!\d)\.|\.(?!\d)|(?<=\w)-(?=\w)", " ", text)
    words = []
    for word in (w.removesuffix("'s") for w in text.split()):
        number = NUMBER_WORDS.get(word)
        if number and number < 10 and words and words[-1] in TENS:
            words.append(str(TENS[words.pop()] + number))  # "twenty five" -> 25
        elif number is not None and word != "one":  # "which one" isn't a number
            words.append(str(number))
        else:
            words.append(FULL_NAMES.get(word, word))
    text = " ".join(str(TENS.get(w, w)) for w in words)
    text = re.sub(r"\b(19|20) (\d\d)\b", r"\1\2", text)  # "twenty twenty" -> 2020
    return re.sub(r"\b(\d+)(?:st|nd|rd|th) (grade|week|day|month|year)\b", r"\2 \1", text)


# ---- Step 1: which part of the chart? ----


def find_name(name: str, question: str, original: str) -> Optional[re.Match]:
    """Find a label in the question, as a whole word."""
    name_tidy = tidy(name)
    if not name_tidy:
        return None
    # A label like "A" is also an everyday word, so it has to be a capital letter.
    if len(name) == 1 and name.isalpha() and not re.search(rf"(?<=\s){name.upper()}\b", original):
        return None
    before = ""
    if name_tidy == "may" and not re.search(r"(?<=\w )May\b|^\W*[Mm]ay\W*$", original):
        # "What may it be?" isn't about May, but "in may" is.
        before = r"(?<=\bin )|(?<=\bto )|(?<=\bfor )|(?<=\band )|(?<=\bfrom )|(?<=\bafter )|(?<=\bsince )|(?<=\bbefore )"
    return re.search(rf"(?:{before})(?<![\w.]){re.escape(name_tidy)}(?![\w]|\.\d)", question)


def find_places(chart: ChartData, question: str, original: str) -> list[Place]:
    """Every x value that the question names, in the order it names them."""
    xs = list(dict.fromkeys(p.x for s in chart.series for p in s.points))
    places = []
    # Longest first, so "New York City" wins over "New York".
    for x in sorted((x for x in xs if isinstance(x, str)), key=len, reverse=True):
        match = find_name(x, question, original)
        if match:
            places.append(Place(x, *match.span()))
            question = question[: match.start()] + "#" * len(match[0]) + question[match.end() :]

    if not any(isinstance(x, str) for x in xs):
        for match in re.finditer(rf"(?<![\w.]){NUMBER}(?!\w)", question):
            number = float(match[1])
            same = [x for x in xs if x == number]
            places.append(Place(same[0] if same else number, *match.span()))
    return sorted(places, key=lambda place: place.start)


def find_series(chart: ChartData, question: str, original: str) -> list[int]:
    return [i for i, s in enumerate(chart.series) if find_name(s.name, question, original)]


def missing_time(chart: ChartData, original: str) -> Optional[str]:
    """A month, day, season or year in the question that this chart doesn't have."""
    labels = [p.x for s in chart.series for p in s.points if isinstance(p.x, str)]
    if not labels:
        return None  # number axes are handled by finding the closest point
    known = tidy(" ".join([chart.title, *labels, *(s.name for s in chart.series)])).split()
    words = re.findall(r"\w+", original.lower())
    asked = [w for w in words if w in MONTHS + DAYS and w != "may"]
    # "In the fall" is a season, but "did it fall" isn't.
    asked += re.findall(
        r"\b(?:in|during|about|over) (?:the )?(spring|summer|fall|autumn|winter)\b", original.lower()
    )
    if any(re.fullmatch(r"(19|20)\d\d", word) for word in known):
        asked += [w for w in words if re.fullmatch(r"(19|20)\d\d", w)]
    return next((w.capitalize() for w in asked if w not in known), None)


def find_range(question: str, places: list[Place]) -> Optional[tuple]:
    """("after 2020") -> (2020, None, ...). Gives start, end, and if they count too."""
    if not places:
        return None
    first = places[0]
    before_it = question[: first.start].rstrip()
    before_it = re.sub(r" (the )?(year|day|week|month|hour|age)$", "", before_it)
    if len(places) >= 2:
        between = question[first.end : places[1].start].strip()
        if has(r"(between|from)$", before_it) and between in ("and", "to", "through", "until"):
            return first.x, places[1].x, True
    if has(r"\b(after|past|beyond)$", before_it):
        return first.x, None, False
    if has(r"\b(since|from|starting in|starting at)$", before_it):
        return first.x, None, True
    if has(r"\b(before|prior to)$", before_it):
        return None, first.x, False
    if has(r"\b(until|till|up to|through)$", before_it):
        return None, first.x, True
    return None


def cut(points: list[Point], part: tuple) -> list[Point]:
    """Only the points inside the range."""
    start, end, inclusive = part
    xs = [p.x for p in points]
    kinds = {isinstance(x, str) for x in (start, end, *xs) if x is not None}
    if len(kinds) > 1:
        return []  # words and numbers can't be put in order together
    if any(isinstance(x, str) for x in xs):
        # Words have no size, so go by where they are on the chart.
        if any(x is not None and x not in xs for x in (start, end)):
            return []
        place = {x: i for i, x in reversed(list(enumerate(xs)))}
        spots = list(range(len(xs)))
        start = None if start is None else place[start]
        end = None if end is None else place[end]
    else:
        spots = xs
    if start is not None and end is not None and start > end:
        start, end = end, start
    return [
        p
        for p, spot in zip(points, spots)
        if (start is None or spot > start or (inclusive and spot == start))
        and (end is None or spot < end or (inclusive and spot == end))
    ]


# ---- Step 2 and 3: what about it, and the answer ----


def find_limit(question: str, unit: str) -> Optional[tuple[bool, float, str]]:
    """ "above 50" -> (True, 50, the question without it)."""
    for above, pattern in ((True, ABOVE), (False, BELOW)):
        match = re.search(rf"{pattern} {NUMBER}(?: (k|thousand|million|billion|trillion)\b)?", question)
        if match:
            number = float(match[1])
            # On a chart in millions, "above 5 million" means 5.
            if match[2] and not has(rf"{match[2]}|\b{match[2][0]}n?\b", unit.lower()):
                number *= SCALES[match[2]]
            return above, number, question[: match.start()] + question[match.end() :]
    return None


def say_limit(chart: ChartData, series: Series, limit: tuple, or_equal: bool) -> str:
    above, number, _ = limit
    points = series.points

    def fits(y: float) -> bool:
        return (y > number if above else y < number) or (or_equal and y == number)

    word = ("at least" if above else "at most") if or_equal else ("above" if above else "below")
    target = f"{word} {say_value(number, chart.y_unit)}"
    found = [say_x(p.x) for p in points if fits(p.y)]
    if len(points) == 1:
        return f"{'Yes' if found else 'No'}. It's {at(chart, points[0])}."
    if not found:
        return f"None of the {len(points)} values are {target}."
    if len(found) > MOST_LISTED:
        found = [*found[:MOST_LISTED], f"{len(found) - MOST_LISTED} more"]
    count = sum(fits(p.y) for p in points)
    return f"{count} of {len(points)} values {'is' if count == 1 else 'are'} {target}: {join(found)}."


def at(chart: ChartData, p: Point) -> str:
    return f"{say_value(p.y, chart.y_unit)} {say_place(p.x, chart.x_label)}"


def difference(chart: ChartData, amount: float) -> str:
    if chart.y_unit.strip().lower() in ("%", "percent"):
        return f"{say_number(abs(amount))} percentage points"
    return say_value(abs(amount), chart.y_unit)


def say_biggest_step(chart: ChartData, points: list[Point], direction: int) -> str:
    """The largest move between two neighbors. Direction: 1 up, -1 down, 0 either."""

    def size(pair) -> float:
        change = pair[1].y - pair[0].y
        return change * direction if direction else abs(change)

    best = max(zip(points, points[1:]), key=size, default=None)
    if best is None or size(best) <= 0:
        return f"It never {({1: 'goes up', -1: 'goes down'}.get(direction, 'changes'))}."
    before, after = best
    word = "increase" if after.y > before.y else "drop"
    return (
        f"The biggest {word} is {difference(chart, after.y - before.y)},"
        f" from {at(chart, before)} to {at(chart, after)}."
    )


def say_biggest_mover(chart: ChartData, series: list[Series], direction: int) -> str:
    """Which series changed the most from its first point to its last."""
    changes = [(s.points[-1].y - s.points[0].y, s.name) for s in series]
    best = max(changes, key=lambda c: c[0] * direction if direction else abs(c[0]))
    parts = [
        f"{name} went {'up' if change > 0 else 'down'} {difference(chart, change)}"
        if change else f"{name} ended where it started"
        for change, name in changes[:MOST_LISTED]
    ]
    if best[0] * direction < 0 or best[0] == 0:
        return f"None of them did from start to end. {join(parts)}."
    return f"{best[1]} did, from start to end. {join(parts)}."


def say_crossings(chart: ChartData, a: Series, b: Series) -> str:
    """When one series passes the other. Only looks where both have a value."""
    other = {p.x: p.y for p in b.points}
    gaps = [(p.x, p.y - other[p.x]) for p in a.points if p.x in other]
    gaps = [gap for gap in gaps if gap[1] != 0]
    crossings = []
    for (x_before, before), (x_after, after) in zip(gaps, gaps[1:]):
        if before * after < 0:
            winner, loser = (a, b) if after > 0 else (b, a)
            start, end = say_x(x_before), say_x(x_after)
            crossings.append(f"{winner.name} passes {loser.name} between {start} and {end}.")
    if not gaps:
        return "Those two are never apart on this chart."
    if not crossings:
        higher, lower = (a, b) if gaps[0][1] > 0 else (b, a)
        return f"They never cross. {higher.name} is higher than {lower.name} wherever they differ."
    return " ".join(crossings[:MOST_LISTED])


def say_rank(chart: ChartData, series: list[Series], highest: bool, rank: int) -> str:
    """The highest or lowest value, or the second, third and so on."""
    everything = [(p, s.name) for s in series for p in s.points]
    values = sorted({p.y for p, _ in everything}, reverse=highest)
    if rank > len(values):
        return f"There are only {len(values)} different values."
    value = values[rank - 1]
    found = [(p, name) for p, name in everything if p.y == value]
    places = []
    for p, name in found[:3]:
        place = say_place(p.x, chart.x_label) if not places else say_x(p.x)
        places.append(f"{place}, for {name}" if len(series) > 1 and name else place)
    if len(found) > 3:
        places.append(f"{len(found) - 3} other points")
    nth = {1: "", 2: "second ", 3: "third ", 4: "fourth "}[rank]
    kind = "highest" if highest else "lowest"
    return f"The {nth}{kind} value is {say_value(value, chart.y_unit)} {join(places)}."


def say_top(chart: ChartData, series: Series, highest: bool, count: int) -> str:
    points = sorted(series.points, key=lambda p: p.y, reverse=highest)[: min(count, MOST_LISTED)]
    listed = [f"{say_x(p.x)} with {say_value(p.y, chart.y_unit)}" for p in points]
    return f"The {'highest' if highest else 'lowest'} {len(points)} are {join(listed)}."


def say_where_value(chart: ChartData, series: Series, number: float) -> str:
    """ "When was it 80?" """
    found = [say_x(p.x) for p in series.points if p.y == number]
    if found:
        return f"It's {say_value(number, chart.y_unit)} {say_place(found[0], chart.x_label)}" + (
            f", and also at {join(found[1:])}." if found[1:] else "."
        )
    closest = min(series.points, key=lambda p: abs(p.y - number))
    return f"It's never exactly {say_number(number)}. The closest is {at(chart, closest)}."


def say_steady(chart: ChartData, points: list[Point], direction: int) -> str:
    """ "Did it go up every year?" """
    word = "up" if direction > 0 else "down"
    wrong = [b for a, b in zip(points, points[1:]) if (b.y - a.y) * direction <= 0]
    if not wrong:
        return f"Yes, it goes {word} every time."
    return f"No. It doesn't go {word} {say_place(wrong[0].x, chart.x_label)}" + (
        f", or at {len(wrong) - 1} other points." if len(wrong) > 2
        else f" or {say_x(wrong[1].x)}." if len(wrong) == 2 else "."
    )


def say_at_place(chart: ChartData, series: list[Series], x: XValue) -> str:
    values = [(s.name, p.y) for s in series for p in s.points if p.x == x]
    if not values:
        nearest = sorted(
            {p.x for s in series for p in s.points if not isinstance(p.x, str)},
            key=lambda other: abs(other - x),
        )[:2]
        return (
            f"There's no point {say_place(x, chart.x_label)}. The closest"
            f" {'are' if len(nearest) > 1 else 'is'} {join([say_x(n) for n in sorted(nearest)])}."
        )
    if len(series) == 1:
        spoken = join([say_value(y, chart.y_unit) for _, y in values[:MOST_LISTED]])
        name = f" for {series[0].name}" if series[0].name else ""
        return f"{capital(spoken)} {say_place(x, chart.x_label)}{name}."
    parts = [f"{name} is {say_value(y, chart.y_unit)}" for name, y in values[:MOST_LISTED]]
    return f"{capital(say_place(x, chart.x_label))}, {join(parts)}."


def say_difference(chart: ChartData, name_a: str, a: float, name_b: str, b: float) -> str:
    if a == b:
        return f"{name_a} and {name_b} are the same, {say_value(a, chart.y_unit)}."
    word = "higher" if a > b else "lower"
    return (
        f"{name_a} is {say_value(a, chart.y_unit)} and {name_b} is {say_value(b, chart.y_unit)},"
        f" so {name_a} is {word} by {difference(chart, a - b)}."
    )


def capital(text: str) -> str:
    return text[:1].upper() + text[1:]


def is_total_silly(unit: str) -> bool:
    """Adding up temperatures or percentages gives a number that means nothing."""
    return unit.strip().lower() in ("%", "percent", "°", "°f", "°c", "degrees")


def for_each(series: list[Series], answer) -> str:
    """Answer once per series, saying which is which if there's more than one."""
    if len(series) == 1:
        return answer(series[0])
    shown = series[:MOST_LISTED]
    return " ".join(f"{s.name or f'Series {i}'}: {answer(s)}" for i, s in enumerate(shown, 1))


def describe(chart: ChartData, series: list[Series], short: bool = False) -> str:
    """The same sentences as the summary, for part of the chart."""

    def one(s: Series) -> str:
        stats = chart_stats(chart.model_copy(update={"series": [s]}))[0]
        return describe_series(chart, stats, short)

    return for_each(series, one)


def say_spread(chart: ChartData, points: list[Point]) -> str:
    low = min(points, key=lambda p: p.y)
    high = max(points, key=lambda p: p.y)
    return (
        f"It goes from {at(chart, low)} to {at(chart, high)},"
        f" a difference of {difference(chart, high.y - low.y)}."
    )


def answer_question(chart: ChartData, question: str, selected: Optional[int] = None) -> str:
    """The answer, ready to be spoken.

    selected is the series the student is on, for a question that doesn't name one.
    """
    words = tidy(question)
    if has(r"\b(why|predict\w*|forecast\w*|will|cause\w*|should)\b", words):
        return NO_REASONS
    if has(r"\b(title|axis|axes|what (kind|type))\b|\babout$", words):
        return introduce(chart)
    if has(r"\bunits?\b", words):
        return f"The values are in {chart.y_unit}." if chart.y_unit else "The chart doesn't give a unit."

    answer = find_answer(chart, words, question, selected)
    if answer is None:
        return HELP
    return f"{answer} {LOW_CONFIDENCE}" if chart.confidence == "low" else answer


def find_answer(
    chart: ChartData, question: str, original: str, selected: Optional[int]
) -> Optional[str]:
    # Step 1: which part of the chart is this about?
    named = find_series(chart, question, original)
    if named:
        series = [chart.series[i] for i in named]
    elif selected is not None and not has(r"\b(which|all|both|every|compare|they)\b", question):
        series = [chart.series[selected]]
    else:
        series = chart.series

    limit = find_limit(question, chart.y_unit)
    if limit:
        question = limit[2]  # so that 50 in "above 50" isn't taken for a place
    # The same goes for 3 in "the top 3".
    top = re.search(rf"\b(?:{EXTREMES}) (\d+)\b|\b(\d+) (?:{EXTREMES})\b", question)
    if top:
        question = question[: top.start()] + re.sub(r"\d+", "", top[0]) + question[top.end() :]
    places = find_places(chart, question, original)
    missing = missing_time(chart, original)
    if missing:
        points = chart.series[0].points
        return f"{missing} isn't on this chart. It goes from {say_x(points[0].x)} to {say_x(points[-1].x)}."

    comparing_places = len(places) == 2 and has(DIFFERENCE, question)
    part = None if comparing_places else find_range(question, places)
    if part:
        series = [s.model_copy(update={"points": cut(s.points, part)}) for s in series]
        series = [s for s in series if s.points]
        if not series:
            return "There are no points in that part of the chart."

    # The question without its labels, since a label could be "Top 10" or "Fall".
    for place in reversed(places):
        question = question[: place.start] + question[place.end :]
    for i in named:
        question = re.sub(rf"\b{re.escape(tidy(chart.series[i].name))}\b", "", question)

    # Step 2: what does it want to know?
    if limit:
        if places and not part:
            wanted = [place.x for place in places]
            series = [
                s.model_copy(update={"points": [p for p in s.points if p.x in wanted]})
                for s in series
            ]
            series = [s for s in series if s.points]
            if not series:
                return say_at_place(chart, chart.series, wanted[0])
        or_equal = has(r"\bat (least|most)\b", tidy(original))
        return for_each(series, lambda s: say_limit(chart, s, limit, or_equal))
    if places and not part:
        return answer_about_places(chart, series, places)
    if top and not has(rf"{UP}|{DOWN}", question):
        highest = not has(LOW, question)
        count = int(top[1] or top[2])
        if 0 < count < 1000:
            return for_each(series, lambda s: say_top(chart, s, highest, count))
    return answer_about_values(chart, series, question, is_part=bool(part), named=bool(named))


def answer_about_places(chart: ChartData, series: list[Series], places: list[Place]) -> str:
    """ "What was it in March?", "Is July higher than May?" """
    xs = [place.x for place in places[:MOST_LISTED]]
    if len(xs) == 2 and len(series) == 1:
        by_x = {p.x: p.y for p in series[0].points}
        if all(x in by_x for x in xs):
            a, b = xs
            return say_difference(chart, say_x(a), by_x[a], say_x(b), by_x[b])
    if len(xs) == 1 and len(series) == 2:
        a, b = ([p.y for p in s.points if p.x == xs[0]] for s in series)
        if a and b:
            answer = say_difference(chart, series[0].name, a[0], series[1].name, b[0])
            return f"{capital(say_place(xs[0], chart.x_label))}, {answer}"
    return " ".join(say_at_place(chart, series, x) for x in xs)


def answer_about_values(
    chart: ChartData, series: list[Series], question: str, is_part: bool, named: bool
) -> Optional[str]:
    """Everything that isn't about one spot: "what's the average?", "is it rising?" """
    unit = chart.y_unit
    ordered = is_ordered(chart.chart_type, series[0].points)
    highest, lowest = has(HIGH, question), has(LOW, question)
    up, down = has(UP, question), has(DOWN, question)
    changing = up or down or has(r"\bchang\w*\b", question)

    if has(r"\bhow many\b", question):
        if has(r"\b(series|lines?|colou?rs?|groups?)\b", question):
            names = join([s.name for s in chart.series if s.name])
            return f"The chart has {len(chart.series)}" + (f": {names}." if names else ".")
        if has(r"\b(points?|bars?|dots?|values?|categor\w*|slices?)\b", question):
            return for_each(series, lambda s: f"The chart has {len(s.points)}.")

    ever_passes = has(r"\bever\b", question) and has(COMPARING, question)
    if len(series) == 2 and (has(CROSS, question) or ever_passes):
        return say_crossings(chart, *series)

    if up != down and ordered and has(r"\b(every|each|always|steadily|constantly)\b", question):
        return for_each(series, lambda s: say_steady(chart, s.points, up - down))
    if changing and ordered and (highest or has(r"\b(fastest|quickest|steepest|sharpest)\b", question)):
        direction = up - down
        about_series = has(r"\b(which|who|what)\b", question) and chart.x_label.lower() not in question.split()
        if len(series) > 1 and about_series and highest:
            return say_biggest_mover(chart, series, direction)
        return for_each(series, lambda s: say_biggest_step(chart, s.points, direction))

    def say_average(s: Series) -> str:
        return f"The average is {say_value(mean(p.y for p in s.points), unit)}."

    if has(r"\b(average|mean|typical|typically)\b", question):
        return for_each(series, say_average)
    if has(r"\b(total|sum|altogether|add up|combined)\b", question):
        if is_total_silly(unit) and chart.chart_type != "pie":
            return f"Adding these up wouldn't mean anything. {for_each(series, say_average)}"
        return for_each(series, lambda s: f"The total is {say_value(sum(p.y for p in s.points), unit)}.")

    # "Which plant is taller?" compares the two. "Which is highest?" is just below.
    comparing = has(DIFFERENCE, question) or has(COMPARING, question)
    if len(series) == 2 and comparing and not (is_part and changing):
        a, b = series
        averages = [mean(p.y for p in s.points) for s in series]
        return "On average, " + say_difference(chart, a.name, averages[0], b.name, averages[1])

    if has(r"\b(range|spread|differen\w*)\b", question) or (highest and lowest):
        return for_each(series, lambda s: say_spread(chart, s.points))

    # "Do students who study longer score higher?" asks about the direction.
    related = has(r"\b(correlat\w*|relat\w*|connect\w*|link\w*|affect\w*)\b", question)
    if related or (chart.chart_type == "scatter" and has(r"^(do|does|is|are)\b.*" + COMPARING, question)):
        return describe(chart, series)

    number = re.search(NUMBER, question)
    if number and has(r"\b(when|which|where|what)\b", question) and not (highest or lowest):
        return for_each(series, lambda s: say_where_value(chart, s, float(number[1])))
    if highest or lowest:
        rank = next((n for word, n in ORDINALS.items() if has(rf"\b{word}\b", question)), 1)
        return say_rank(chart, series, highest, rank)
    if has(r"\b(start|starts|started|begin|begins|began|first|beginning)\b", question):
        return for_each(series, lambda s: f"It starts at {at(chart, s.points[0])}.")
    if has(r"\b(end|ends|ended|last|finish\w*|latest)\b", question):
        return for_each(series, lambda s: f"It ends at {at(chart, s.points[-1])}.")

    if changing and not ordered:
        return "This chart's points aren't in a time order, so it doesn't rise or fall."
    overall = r"\b(trend|pattern|overall|happen\w*|going on|shape|summar\w*|describe)\b"
    if is_part or changing or has(overall, question):
        return describe(chart, series)
    if named:
        return describe(chart, series, short=True)
    return None
