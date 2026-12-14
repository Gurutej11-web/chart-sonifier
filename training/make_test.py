"""Makes the test pictures, with nothing in common with the training ones.

A model can score well just by learning what matplotlib looks like. So these charts
are drawn shape by shape with Pillow, in the plainer style of web charts, and the
"not a chart" pictures come from code the model has never seen either.

    python training/make_test.py
"""

import math
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from shared import DATA, LABELS, prepare

PER_LABEL = 400
PALETTES = [
    ["#4e79a7", "#f28e2b", "#e15759", "#76b7b2", "#59a14f", "#edc948"],
    ["#003f5c", "#58508d", "#bc5090", "#ff6361", "#ffa600", "#7a5195"],
    ["#1b9e77", "#d95f02", "#7570b3", "#e7298a", "#66a61e", "#e6ab02"],
    ["#222222", "#777777", "#aaaaaa", "#555555", "#999999", "#333333"],
]
SHARPNESS = 2  # drawn at double size, then shrunk, for smooth edges


class Page:
    def __init__(self):
        self.w = random.randint(380, 900) * SHARPNESS
        self.h = random.randint(260, 600) * SHARPNESS
        self.dark = random.random() < 0.2
        self.back = "#16181d" if self.dark else random.choice(["#ffffff", "#ffffff", "#fbf7ef", "#f3f5f8"])
        self.ink = "#d8dbe2" if self.dark else "#3c4250"
        self.faint = "#34383f" if self.dark else "#dde1e8"
        self.image = Image.new("RGB", (self.w, self.h), self.back)
        self.draw = ImageDraw.Draw(self.image)
        self.colors = random.sample(random.choice(PALETTES), 6)
        self.font = ImageFont.load_default(random.randint(11, 15) * SHARPNESS)
        self.left, self.right = int(self.w * 0.1), int(self.w * 0.96)
        self.top, self.bottom = int(self.h * 0.17), int(self.h * 0.86)

    def text(self, x, y, words, anchor="mm"):
        self.draw.text((x, y), str(words), fill=self.ink, font=self.font, anchor=anchor)

    def finish(self):
        return self.image.resize((self.w // SHARPNESS, self.h // SHARPNESS), Image.Resampling.LANCZOS)

    def axes(self):
        ticks = random.randint(3, 7)
        top_value = random.choice([1, 10, 25, 100, 5000])
        gridlines = random.random() < 0.8
        for i in range(ticks + 1):
            y = self.bottom - (self.bottom - self.top) * i / ticks
            if gridlines or i == 0:
                self.draw.line((self.left, y, self.right, y), fill=self.faint if i else self.ink, width=SHARPNESS)
            self.text(self.left - 8 * SHARPNESS, y, round(top_value * i / ticks, 1), "rm")
        if random.random() < 0.8:
            self.text(self.w / 2, self.h * 0.07, "Results by " + random.choice(["week", "city", "class", "team"]))
        if random.random() < 0.4:
            for i in range(random.randint(2, 4)):
                x = self.left + i * 80 * SHARPNESS
                self.draw.rectangle((x, self.top - 24 * SHARPNESS, x + 10 * SHARPNESS, self.top - 14 * SHARPNESS), fill=self.colors[i])
                self.text(x + 16 * SHARPNESS, self.top - 19 * SHARPNESS, f"Set {i + 1}", "lm")

    def x(self, share):
        return self.left + share * (self.right - self.left)

    def y(self, share):
        return self.bottom - share * (self.bottom - self.top)


def walk(count):
    """A wandering series between 0 and 1."""
    steps = np.cumsum(np.random.normal(random.uniform(-0.5, 0.5), 1, count))
    return 0.08 + 0.84 * (steps - steps.min()) / (np.ptp(steps) or 1)


def bar(page):
    page.axes()
    count, groups = random.randint(3, 14), random.choice([1, 1, 2, 3])
    gap = random.uniform(0.15, 0.5)
    for g in range(groups):
        for i in range(count):
            value = random.uniform(0.05, 0.95)
            slot = (page.right - page.left) / count
            width = slot * (1 - gap) / groups
            x = page.left + i * slot + slot * gap / 2 + g * width
            page.draw.rectangle((x, page.y(value), x + width, page.bottom), fill=page.colors[g])
    for i in range(count):
        page.text(page.x((i + 0.5) / count), page.bottom + 14 * SHARPNESS, chr(65 + i))


def line(page):
    page.axes()
    count = random.randint(4, 60)
    dots = count < 20 and random.random() < 0.6
    for s in range(random.choice([1, 1, 2, 3])):
        spots = [(page.x((i + 0.5) / count), page.y(v)) for i, v in enumerate(walk(count))]
        page.draw.line(spots, fill=page.colors[s], width=random.randint(2, 4) * SHARPNESS, joint="curve")
        if dots:
            r = random.randint(3, 6) * SHARPNESS
            for x, y in spots:
                page.draw.ellipse((x - r, y - r, x + r, y + r), fill=page.colors[s])
    for i in range(0, count, max(1, count // 8)):
        page.text(page.x((i + 0.5) / count), page.bottom + 14 * SHARPNESS, 2000 + i)


def scatter(page):
    page.axes()
    tilt = random.uniform(-0.8, 0.8)
    for s in range(random.choice([1, 1, 2])):
        r = random.uniform(2.5, 7) * SHARPNESS
        for _ in range(random.randint(8, 120)):
            x = random.uniform(0.03, 0.97)
            y = min(0.97, max(0.03, 0.5 + tilt * (x - 0.5) + random.gauss(0, 0.13)))
            box = (page.x(x) - r, page.y(y) - r, page.x(x) + r, page.y(y) + r)
            page.draw.ellipse(box, fill=page.colors[s])
    for i in range(6):
        page.text(page.x(i / 5), page.bottom + 14 * SHARPNESS, i * 10)


def pie(page):
    r = min(page.w, page.h) * random.uniform(0.28, 0.42)
    cx, cy = page.w * random.choice([0.35, 0.5]), page.h * 0.53
    shares = np.random.uniform(0.4, 3, random.randint(2, 6))
    angle = -90.0
    for i, share in enumerate(shares / shares.sum()):
        page.draw.pieslice(
            (cx - r, cy - r, cx + r, cy + r), angle, angle + share * 360, fill=page.colors[i],
            outline=page.back, width=SHARPNESS * 2,
        )
        middle = math.radians(angle + share * 180)
        page.text(cx + r * 0.75 * math.cos(middle), cy + r * 0.75 * math.sin(middle), f"{share:.0%}")
        angle += share * 360
    if random.random() < 0.4:
        hole = r * random.uniform(0.45, 0.65)
        page.draw.ellipse((cx - hole, cy - hole, cx + hole, cy + hole), fill=page.back)
    page.text(page.w / 2, page.h * 0.06, "Share of the total")


def not_a_chart(page):
    d, w, h = page.draw, page.w, page.h
    kind = random.choice(["map", "face", "letter", "city", "night", "form", "stripes"])
    if kind == "map":  # regions with uneven borders
        seeds = np.random.uniform(0, 1, (random.randint(6, 20), 2))
        grid = np.stack(np.meshgrid(np.linspace(0, 1, 200), np.linspace(0, 1, 140)), -1)
        grid += 0.02 * np.sin(grid[..., ::-1] * 40)
        owner = ((grid[:, :, None] - seeds) ** 2).sum(-1).argmin(-1)
        colors = np.random.randint(90, 235, (len(seeds), 3))
        return Image.fromarray(colors[owner].astype(np.uint8)).resize((w // 2, h // 2))
    if kind == "face":
        r = h * random.uniform(0.2, 0.38)
        d.rectangle((0, 0, w, h), fill=random.choice(page.colors))
        d.ellipse((w / 2 - r * 1.8, h - r, w / 2 + r * 1.8, h + r * 2), fill=random.choice(page.colors))
        d.ellipse((w / 2 - r * 0.8, h / 2 - r, w / 2 + r * 0.8, h / 2 + r), fill="#c68e6a")
        for side in (-1, 1):
            d.ellipse((w / 2 + side * r * 0.35 - 9, h / 2 - 20, w / 2 + side * r * 0.35 + 9, h / 2), fill="#222222")
        d.arc((w / 2 - r * 0.4, h / 2, w / 2 + r * 0.4, h / 2 + r * 0.6), 10, 170, fill="#7c2f2f", width=8)
        return page.finish().filter(ImageFilter.GaussianBlur(random.uniform(0, 3)))
    if kind == "letter":
        for i in range(random.randint(6, 20)):
            length = random.uniform(0.4, 0.95)
            words = " ".join(random.choices(["the", "school", "and", "river", "found", "quiet", "of"], k=30))
            d.text((w * 0.06, 30 + i * 22 * SHARPNESS), words[: int(90 * length)], fill=page.ink, font=page.font)
    if kind == "city":  # buildings against the sky, easily mistaken for bars
        d.rectangle((0, 0, w, h), fill=random.choice(["#9ecbe8", "#f3b27a", "#25304f"]))
        x = 0
        while x < w:
            wide, tall = random.randint(60, 200), random.uniform(0.2, 0.8) * h
            shade = random.randint(40, 150)
            d.rectangle((x, h - tall, x + wide, h), fill=(shade, shade, shade + 15))
            for wy in range(int(h - tall) + 16, h, 40):
                for wx in range(x + 12, x + wide - 16, 32):
                    d.rectangle((wx, wy, wx + 12, wy + 18), fill=random.choice(["#ffe9a8", "#2b2f3a"]))
            x += wide
    if kind == "night":  # stars, easily mistaken for a scatter plot
        d.rectangle((0, 0, w, h), fill="#0a0d1f")
        for _ in range(random.randint(80, 500)):
            x, y, r = random.uniform(0, w), random.uniform(0, h), random.uniform(1, 4)
            d.ellipse((x - r, y - r, x + r, y + r), fill="#f4f1de")
        d.ellipse((w * 0.7, h * 0.12, w * 0.7 + 150, h * 0.12 + 150), fill="#f4f1de")
    if kind == "form":
        for i in range(random.randint(3, 6)):
            y = 40 + i * h / 7
            d.text((w * 0.1, y), random.choice(["Name", "Email", "City"]), fill=page.ink, font=page.font)
            d.rounded_rectangle((w * 0.1, y + 34, w * 0.9, y + 80), 10, outline=page.ink, width=2)
        d.rounded_rectangle((w * 0.1, h * 0.87, w * 0.3, h * 0.95), 10, fill=page.colors[0])
    if kind == "stripes":
        step = random.randint(30, 120)
        for i in range(-h, w, step * 2):
            d.polygon([(i, 0), (i + step, 0), (i + step + h, h), (i + h, h)], fill=page.colors[0])
    return None


DRAW = {"bar": bar, "line": line, "scatter": scatter, "pie": pie, "not_a_chart": not_a_chart}


def on_a_slide(chart):
    """The chart takes up about a third to half of a class slide."""
    slide = Image.new("RGB", (1280, 720), random.choice(["#ffffff", "#f7f7fb", "#1c2331"]))
    draw = ImageDraw.Draw(slide)
    ink = "#ffffff" if slide.getpixel((5, 5))[0] < 99 else "#30343f"
    big, small = ImageFont.load_default(44), ImageFont.load_default(24)
    draw.text((60, 50), random.choice(["What we found", "Lesson 4: Data", "Reading graphs"]), fill=ink, font=big)
    chart_left = random.random() < 0.5
    for i in range(random.randint(3, 7)):
        words = " ".join(random.choices(["the", "school", "river", "grew", "each", "week"], k=6))
        draw.text((740 if chart_left else 60, 180 + i * 62), "• " + words, fill=ink, font=small)
    chart = chart.resize((random.randint(560, 660), random.randint(380, 490)))
    slide.paste(chart, (40 if chart_left else 1240 - chart.width, 160))
    return slide


def main():
    random.seed(2026)
    np.random.seed(2026)
    pictures, labels = [], []
    for label, name in enumerate(LABELS):
        for _ in range(PER_LABEL):
            page = Page()
            image = DRAW[name](page) or page.finish()
            pictures.append(prepare(image))
            labels.append(label)
    DATA.mkdir(exist_ok=True)
    np.savez(DATA / "test.npz", pictures=np.stack(pictures), labels=np.array(labels))

    slides, slide_labels = [], []
    for label, name in enumerate(LABELS[:4]):
        for _ in range(100):
            page = Page()
            DRAW[name](page)
            slides.append(prepare(on_a_slide(page.finish())))
            slide_labels.append(label)
    np.savez(DATA / "slides.npz", pictures=np.stack(slides), labels=np.array(slide_labels))

    sheet = Image.new("RGB", (12 * 132, len(LABELS) * 132), "#888888")
    for label in range(len(LABELS)):
        for i in range(12):
            sheet.paste(Image.fromarray(pictures[label * PER_LABEL + i]), (i * 132 + 2, label * 132 + 2))
    sheet.save(DATA / "test_examples.png")
    print(f"Made {len(pictures)} test pictures and {len(slides)} slides")


if __name__ == "__main__":
    main()
