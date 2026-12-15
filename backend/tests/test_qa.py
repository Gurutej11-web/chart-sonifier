from pathlib import Path

import pytest

from describe import LOW_CONFIDENCE
from qa import HELP, NO_REASONS, answer_question, tidy
from schema import ChartData

CHARTS = {
    path.stem: ChartData.model_validate_json(path.read_text("utf-8"))
    for path in (Path(__file__).parents[2] / "test_charts").glob("*.json")
}
WEATHER = CHARTS["line_temperature"]
MONEY = CHARTS["bar_fundraiser"]
ENERGY = CHARTS["grouped_bar_energy"]
PLANTS = CHARTS["multi_line_plants"]
STUDY = CHARTS["scatter_study"]


def chart_of(points, **fields):
    series = [{"name": "", "points": [{"x": x, "y": y} for x, y in points]}]
    data = {"chart_type": "bar", "confidence": "high", "series": series, **fields}
    return ChartData.model_validate(data)


STATES = chart_of([("New York", 19.6), ("New Mexico", 2.1), ("Texas", 30.5)], y_unit="millions")


@pytest.mark.parametrize(
    "chart, question, answer",
    [
        # One spot on the chart
        (WEATHER, "What was it in March?", "73 degrees Fahrenheit in Mar."),
        (WEATHER, "May", "87 degrees Fahrenheit in May."),
        (PLANTS, "how tall were they on day 12", "There's no point at Day 12. The closest are 10 and 15."),
        (WEATHER, "what was it on Tuesday", "Tuesday isn't on this chart. It goes from Jan to Dec."),
        (WEATHER, "when is it 80 degrees", "It's 80 degrees Fahrenheit in Apr."),
        (WEATHER, "when is it 79", "It's never exactly 79. The closest is 80 degrees Fahrenheit in Apr."),
        # Highest and lowest
        (WEATHER, "When was it highest?", "The highest value is 97 degrees Fahrenheit in Aug."),
        (WEATHER, "What may the lowest be?", "The lowest value is 62 degrees Fahrenheit in Jan."),
        (WEATHER, "lowest after june", "The lowest value is 64 degrees Fahrenheit in Dec."),
        (ENERGY, "what's the highest?", "The highest value is 30 percent in 2021, for Coal."),
        (MONEY, "second highest", "The second highest value is 1,850 dollars in Grade 10."),
        (MONEY, "top 2 grades", "The highest 2 are Grade 12 with 2,400 dollars and Grade 10 with 1,850 dollars."),
        # Above and below
        (MONEY, "which raised more than $1,600?", "2 of 4 values are above 1,600 dollars: Grade 10 and Grade 12."),
        (MONEY, "did 11th grade raise over 2 thousand", "No. It's 1,500 dollars in Grade 11."),
        (WEATHER, "ever below 50?", "None of the 12 values are below 50 degrees Fahrenheit."),
        (STATES, "who has over 10 million", "2 of 3 values are above 10 million: New York and Texas."),
        # Averages and totals
        (WEATHER, "average from may to august", "The average is 93 degrees Fahrenheit."),
        (MONEY, "how much altogether", "The total is 6,950 dollars."),
        # Comparing
        (ENERGY, "when did solar pass coal", "Solar passes Coal between 2023 and 2024."),
        (PLANTS, "which plant grew the most", "Sun did, from start to end. Sun went up 19 cm and Shade went up 7 cm."),
        (PLANTS, "who is taller on day twenty", "At Day 20, Sun is 18 cm and Shade is 8 cm, so Sun is higher by 10 cm."),
        # Change
        (WEATHER, "fastest drop", "The biggest drop is 11 degrees Fahrenheit, from 82 degrees Fahrenheit in Oct to 71 degrees Fahrenheit in Nov."),
        (ENERGY, "did coal fall every year", "Yes, it goes down every time."),
        (STATES, "is it going up", "This chart's points aren't in a time order, so it doesn't rise or fall."),
    ],
)  # fmt: skip
def test_answers(chart, question, answer):
    assert answer_question(chart, question) == answer


def test_what_happened_after_only_uses_that_part():
    answer = answer_question(WEATHER, "What happened after June?")
    assert "starts at 96 degrees Fahrenheit in Jul" in answer
    assert "62" not in answer  # that's January


def test_total_of_temperatures_is_refused():
    assert answer_question(WEATHER, "total").startswith("Adding these up wouldn't mean anything.")


def test_longer_label_wins():
    answer = answer_question(STATES, "is New York bigger than New Mexico")
    assert answer.startswith("New York is 19.6 million and New Mexico is 2.1 million")


def test_series_named_sun_is_not_sunday():
    assert answer_question(PLANTS, "how tall is the sun plant at the end") == "It ends at 21 cm at Day 25."


def test_one_letter_labels_need_a_capital():
    chart = chart_of([("A", 1), ("B", 2)])
    assert answer_question(chart, "what is A") == "1 for A."
    assert answer_question(chart, "what is a joke") == HELP


def test_selected_series_is_used_unless_another_is_named():
    assert answer_question(ENERGY, "highest", 0) == "The highest value is 20 percent in 2024."
    assert answer_question(ENERGY, "highest coal", 0) == "The highest value is 30 percent in 2021."


def test_never_guesses():
    assert answer_question(WEATHER, "tell me a joke") == HELP
    assert answer_question(WEATHER, "Why did it drop?") == NO_REASONS
    assert answer_question(WEATHER, "what will it be next year") == NO_REASONS


def test_hard_to_read_charts_say_so():
    shaky = WEATHER.model_copy(update={"confidence": "low"})
    assert answer_question(shaky, "highest").endswith(LOW_CONFIDENCE)
    assert answer_question(shaky, "tell me a joke") == HELP


@pytest.mark.parametrize(
    "spoken, plain",
    [
        ("Over 42,000?", "over 42000"),
        ("day twenty five", "day 25"),
        ("since twenty twenty", "since 2020"),
        ("the 11th grade", "the grade 11"),
        ("in Sept.", "in september"),
        ("which one", "which one"),
    ],
)
def test_tidy(spoken, plain):
    assert tidy(spoken) == plain


def two_series(name_a, a, name_b, b, unit="", chart_type="line"):
    series = [
        {"name": name, "points": [{"x": x, "y": y} for x, y in points]}
        for name, points in ((name_a, a), (name_b, b))
    ]
    data = {"chart_type": chart_type, "confidence": "high", "series": series, "y_unit": unit}
    return ChartData.model_validate(data)


LABS = two_series(
    "Lab A", [("Mon", 68), ("Tue", 72), ("Thu", 71), ("Fri", 69)],
    "Lab B", [("Mon", 65), ("Tue", 67), ("Thu", 74), ("Fri", 72)], unit="°F",
)  # fmt: skip
NAIROBI = two_series(
    "Nairobi", [(2019, 60), (2020, 65), (2021, 70)], "Mombasa", [(2019, 55), (2020, 58), (2021, 62)], "%"
)
GRADES = chart_of([("A", 12), ("B", 25), ("C", 30), ("D", 20), ("F", 13)], y_unit="%")
FRUIT = chart_of([("Apple", 100), ("Banana", 150), ("Orange", 80)])
GROUPS = two_series(
    "Irish", [(1840, 47), (1860, 32)], "Germans", [(1840, 35), (1860, 40)], "%", chart_type="bar"
)


# Questions from the practice set that Adaption made (see questions/README.md).
@pytest.mark.parametrize(
    "chart, question, answer",
    [
        # Two questions in one
        (FRUIT, "whats the total for apple and why is banana so high?",
         "100 for Apple. The chart can't say why, or what comes next."),
        (FRUIT, "y did banana sell more?", NO_REASONS),
        (FRUIT, "which sold most? also which sold least?",
         "The highest value is 150 for Banana. The lowest value is 80 for Orange."),
        # Ranking
        (FRUIT, "rank the fruits from most to least sales.", "Highest first: Banana, 150; Apple, 100; Orange, 80."),
        (FRUIT, "put them in order from least to most", "Lowest first: Orange, 80; Apple, 100; Banana, 150."),
        (GROUPS, "rank the three groups by size in 1860",
         "In 1860, highest first: Germans, 40 percent; Irish, 32 percent."),
        # Plural and short names
        (GRADES, "is the percent of Ds bigger than the percent of Fs?",
         "D is 20 percent and F is 13 percent, so D is higher by 7 percentage points."),
        (GROUPS, "when did german immigrants pass the irish?", "Germans passes Irish between 1840 and 1860."),
        (LABS, "wich day was lab b hotter than lab a?", "Lab B is higher than Lab A at Thu and Fri."),
        (LABS, "when was lab a colder than b?", "Lab A is lower than Lab B at Thu and Fri."),
        (LABS, "how much hotter was lab a than b on tuesday",
         "On Tue, Lab A is 72 degrees Fahrenheit and Lab B is 67 degrees Fahrenheit, so Lab A is higher by 5 degrees Fahrenheit."),
        # A number that is a value, not a place
        (NAIROBI, "when did nairobi hit 70 percent?", "It's 70 percent in 2021."),
        (chart_of([(1, 2), (2, 3), (3, 4), (4, 5)], x_label="Day"), "total distance run in 4 days?", "The total is 14."),
        # Change between two places
        (chart_of([("20C", 6), ("100C", 7.7), ("313C", 12)], y_unit="J"),
         "how much did it go up from 20C to 313C, like 4 times?",
         "It goes from 6 J for 20C to 12 J for 313C, up 6 J. That's 2 times as much."),
        (FRUIT, "what do apple and orange add up to in total?", "Together, Apple and Orange add up to 180."),
    ],
)  # fmt: skip
def test_practice_set_questions(chart, question, answer):
    assert answer_question(chart, question) == answer


SPORTS = two_series("Male", [(1990, 43.2), (2000, 45.7), (2009, 46.0)], "Female", [(1990, 27.9), (2000, 30.1), (2009, 34.0)], "%")


@pytest.mark.parametrize(
    "chart, question, answer",
    [
        (SPORTS, "whens the biggest gap between boys and girls?",
         "The biggest gap is 15.6 percentage points, in 2000: Male is 45.7 percent and Female is 30.1 percent."),
        (LABS, "do the lines cross at any point or is lab A always hotter?",
         "Lab B passes Lab A between Tue and Thu."),
        (chart_of([("Jun", 80), ("Jul", 120)], y_unit="$"), "what month was the cheapest?",
         "The lowest value is 80 dollars in Jun."),
        (chart_of([(20, 80), (30, 60)], x_label="Temp", y_unit="%"), "what is the humidity when it is 30 degrees?",
         "60 percent at Temp 30."),
        (FRUIT, "what will apple sell next year? and why?", NO_REASONS),
    ],
)  # fmt: skip
def test_more_practice_set_questions(chart, question, answer):
    assert answer_question(chart, question) == answer
