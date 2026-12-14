"""Makes the training pictures: random charts, and things that aren't charts.

Every chart is drawn from random numbers, so every label is certain to be right. The
only outside pictures are two sample photos that come with scikit-learn (china.jpg and
flower.jpg, CC BY), which get cut up for "not a chart". Run from the repo root:

    python training/make_data.py            # 4,000 of each kind
    python training/make_data.py 50         # a quick small set
"""

import io
import random
import sys
import warnings
from multiprocessing import Pool

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont
from sklearn.datasets import load_sample_images

from shared import DATA, LABELS, prepare

WORDS = (
    "Sales Growth Year Month Total Rate Students Energy Water Score Price Average Count Region "
    "Population Temperature Time Share Income Speed Height Weight North South Group Test"
).split()
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
FONTS = ["DejaVu Sans", "DejaVu Serif", "Arial", "Georgia", "Verdana", "Courier New"]
STYLES = [s for s in plt.style.available if not s.startswith("_")]
PHOTOS = [Image.fromarray(photo) for photo in load_sample_images().images]


def phrase(low=1, high=4):
    return " ".join(random.choices(WORDS, k=random.randint(low, high)))


def random_color():
    return tuple(random.randint(0, 255) for _ in range(3))


# ---- Charts ----


def random_values(count):
    """Numbers with a random shape: climbing, falling, wavy or just noisy."""
    t = np.linspace(0, 1, count)
    shape = random.choice(
        [
            t * random.uniform(-3, 3),
            np.sin(t * random.uniform(2, 12) + random.uniform(0, 6)),
            np.cumsum(np.random.normal(size=count)) / 3,
            np.exp(t * random.uniform(-3, 3)),
            np.zeros(count),
        ]
    )
    values = shape + np.random.normal(0, random.choice([0, 0.05, 0.2, 0.6]), count)
    values = values - values.min() + random.uniform(0, 1.5)
    return values * 10 ** random.uniform(-1, 5)


def draw_bar(ax):
    groups = random.choice([1, 1, 1, 2, 3, 4])
    count = random.randint(2, 24 if groups == 1 else 8)
    sideways = random.random() < 0.25
    stacked = groups > 1 and random.random() < 0.4
    width = random.uniform(0.5, 1.0) if groups == 1 or stacked else 0.8 / groups
    spots = np.arange(count)
    total = np.zeros(count)
    edge = random.choice([None, None, "black", "white"])
    for g in range(groups):
        values = random_values(count)
        where = spots if stacked or groups == 1 else spots + g * width
        color = [random_hex() for _ in spots] if groups == 1 and random.random() < 0.2 else None
        options = {"label": phrase(1, 1), "edgecolor": edge, "color": color}
        if sideways:
            ax.barh(where, values, width, left=total if stacked else None, **options)
        else:
            ax.bar(where, values, width, bottom=total if stacked else None, **options)
        total += values
    names = random.choice([MONTHS * 2, [phrase(1, 2) for _ in spots], list(range(2000, 2030))])
    (ax.set_yticks if sideways else ax.set_xticks)(spots, names[:count])
    if not sideways and count > 8:
        ax.tick_params(axis="x", rotation=random.choice([45, 90]))
    return groups


def random_hex():
    return "#%02x%02x%02x" % random_color()


def draw_line(ax):
    lines = random.choice([1, 1, 1, 2, 3, 5])
    count = random.choice([random.randint(2, 15), random.randint(15, 300)])
    marker = random.choice(["", "", "o", "s", "^", "."]) if count < 40 else ""
    for _ in range(lines):
        values = random_values(count)
        if lines > 1:
            values = values / values.max() * random.uniform(0.3, 1)
        ax.plot(
            values,
            marker=marker,
            linewidth=random.uniform(0.8, 4),
            linestyle=random.choice(["-", "-", "-", "--", "-."]),
            drawstyle=random.choice(["default"] * 8 + ["steps-mid"]),
            label=phrase(1, 1),
        )
        if random.random() < 0.15:
            ax.fill_between(range(count), values, alpha=random.uniform(0.2, 0.9))
    if count <= 12:
        ax.set_xticks(range(count), MONTHS[:count])
    return lines


def draw_scatter(ax):
    groups = random.choice([1, 1, 2, 3])
    for _ in range(groups):
        count = random.choice([random.randint(4, 12), random.randint(12, 50), random.randint(50, 400)])
        x = np.random.normal(random.uniform(0, 4), 1, count)
        y = x * random.uniform(-2, 2) + np.random.normal(0, random.uniform(0.1, 3), count)
        sizes = np.random.uniform(10, 300, count) if random.random() < 0.15 else random.choice([random.uniform(2, 12), random.uniform(8, 70)])
        ax.scatter(
            x, y, s=sizes, alpha=random.uniform(0.4, 1), marker=random.choice("ooooosx^"),
            label=phrase(1, 1),
        )
        if random.random() < 0.35:  # a line or curve that fits the dots
            across = np.linspace(x.min(), x.max(), 50)
            curve = np.polyval(np.polyfit(x, y, random.choice([1, 1, 2])), across)
            style = random.choice(["-", "--", ":"])
            ax.plot(across, curve, linestyle=style, linewidth=random.uniform(0.7, 2.5), color=random_hex())
        if count < 60 and random.random() < 0.25:  # names next to some of the dots
            for i in random.sample(range(count), min(count, random.randint(2, 12))):
                ax.annotate(f" {phrase(1, 1)}", (x[i], y[i]), fontsize=random.uniform(5, 9))
    return groups


def draw_pie(ax):
    count = random.randint(2, 9)
    hole = random.random() < 0.35
    ax.pie(
        np.random.uniform(0.3, 3, count),
        labels=[phrase(1, 2) for _ in range(count)] if random.random() < 0.7 else None,
        autopct="%1.0f%%" if random.random() < 0.5 else None,
        startangle=random.uniform(0, 360),
        wedgeprops={"width": random.uniform(0.3, 0.6)} if hole else None,
        explode=[random.choice([0, 0, 0, 0.1]) for _ in range(count)],
    )
    return count


DRAW = {"bar": draw_bar, "line": draw_line, "scatter": draw_scatter, "pie": draw_pie}


def web_style(ax, kind):
    """How news and data websites draw charts: no box around them, faint gridlines,
    and the names of the lines written next to them instead of in a legend."""
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_visible(random.random() < 0.7)
    ax.tick_params(length=0, labelcolor=random.choice(["#555555", "#888888", "#333333"]))
    ax.grid(axis=random.choice("yyx"), color="#cccccc", linestyle=random.choice([":", "--", "-"]), linewidth=0.7)
    ending = random.choice(["%", " years", "k", " t", "", ""])
    if random.random() < 0.6 and kind == "line":
        ax.yaxis.set_major_formatter(lambda value, _: f"{value:g}{ending}")
    if kind == "line" and random.random() < 0.8:
        for line in ax.lines:
            line.set(linewidth=random.uniform(0.8, 2.2), linestyle="-")
            xs, ys = line.get_data()
            ax.annotate(
                f" {phrase(1, 2)}", (xs[-1], ys[-1]), color=line.get_color(),
                fontsize=random.uniform(6, 11), va="center", annotation_clip=False,
            )
    for _ in range(random.choice([0, 0, 1, 2])):  # notes written on the chart
        ax.text(
            random.uniform(0.1, 0.7), random.uniform(0.2, 0.95), phrase(2, 4),
            transform=ax.transAxes, fontsize=random.uniform(6, 13), color=random_hex(),
        )


def make_chart(kind):
    style = random.choice([["default"], ["default"], [random.choice(STYLES)]])
    with plt.style.context(style), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        plt.rcParams["font.family"] = random.choice(FONTS)
        plt.rcParams["font.size"] = random.uniform(7, 16)
        if random.random() < 0.5:
            plt.rcParams["axes.prop_cycle"] = plt.cycler(color=[random_hex() for _ in range(9)])
        if random.random() < 0.3:
            plt.rcParams["figure.facecolor"] = plt.rcParams["axes.facecolor"] = random.choice(
                ["white", "#fafafa", "#f5f0e6", "#111111", "#1e1e2e", "#eef4ff"]
            )
        size = (random.uniform(4, 10), random.uniform(3, 6))
        # Sometimes a few small charts of the same kind, side by side.
        rows, columns = random.choice([(1, 1)] * 8 + [(1, 2), (2, 2)])
        fig, grid_of_axes = plt.subplots(
            rows, columns, figsize=size, dpi=random.choice([60, 80, 110]), squeeze=False
        )
        ax, *others = grid_of_axes.flat
        if kind != "pie" and random.random() < 0.15:
            plot_color = random.choice(["#fdf6d3", "#e8eef7", "#eeeeee", "#f3e9dc"])
            for each in grid_of_axes.flat:
                each.set_facecolor(plot_color)
        labelled = DRAW[kind](ax)
        for other in others:
            DRAW[kind](other)
        from_web = kind != "pie" and random.random() < 0.35
        if random.random() < 0.75:
            ax.set_title(phrase(2, 5), loc=random.choice(["center", "left"]))
        if from_web:
            web_style(ax, kind)
        elif kind != "pie":
            if random.random() < 0.6:
                ax.set(xlabel=phrase(1, 2), ylabel=phrase(1, 2))
            grid = random.choice([None, "both", "y", "y"])
            if grid:
                ax.grid(axis=grid, alpha=random.uniform(0.2, 1))
            if random.random() < 0.4:
                ax.spines[["top", "right"]].set_visible(False)
            if random.random() < 0.08:
                ax.axis("off")
        if labelled > 1 and random.random() < (0.3 if from_web else 0.8):
            ax.legend()
        if random.random() < 0.7:
            fig.tight_layout()
        file = io.BytesIO()
        fig.savefig(file, format="png")
        plt.close(fig)
    return Image.open(file).convert("RGB")


# ---- Not charts ----


def font(size):
    name = random.choice(["Arial.ttf", "Georgia.ttf", "DejaVuSans.ttf"])
    try:
        return ImageFont.truetype(name, size)
    except OSError:
        return ImageFont.load_default(size)


def canvas():
    size = (random.randint(300, 900), random.randint(220, 650))
    light = random.random() < 0.7
    shade = random.randint(225, 255) if light else random.randint(0, 50)
    image = Image.new("RGB", size, (shade,) * 3 if random.random() < 0.7 else random_color())
    return image, ImageDraw.Draw(image), "#222222" if light else "#eeeeee"


def photo():
    """A random piece of a real photo, changed so it's different every time."""
    source = random.choice(PHOTOS)
    width = random.randint(60, source.width)
    height = random.randint(50, source.height)
    left = random.randint(0, source.width - width)
    top = random.randint(0, source.height - height)
    image = source.crop((left, top, left + width, top + height)).rotate(random.choice([0, 90, 180, 270]))
    for change in (ImageEnhance.Color, ImageEnhance.Brightness, ImageEnhance.Contrast):
        image = change(image).enhance(random.uniform(0.4, 1.6))
    red, green, blue = image.split()
    return Image.merge("RGB", random.sample([red, green, blue], 3))


def cloudy():
    """Soft random texture. Its mix of big and small details is like a real photo's."""
    size = 160
    across = np.fft.fftfreq(size)
    distance = np.hypot(across[:, None], across[None, :])
    distance[0, 0] = 1
    layers = []
    shared = np.random.normal(size=(size, size))
    for _ in range(3):
        noise = shared + np.random.normal(size=(size, size)) * random.uniform(0, 1)
        layer = np.fft.ifft2(np.fft.fft2(noise) / distance ** random.uniform(0.8, 1.8)).real
        layer = (layer - layer.min()) / np.ptp(layer)
        layers.append(layer * random.randint(120, 255))
    image = Image.fromarray(np.stack(layers, -1).astype(np.uint8))
    draw = ImageDraw.Draw(image)
    for _ in range(random.randint(0, 5)):  # a few objects in the scene
        x, y, r = random.randint(0, 160), random.randint(0, 160), random.randint(8, 60)
        draw.ellipse((x - r, y - r * random.uniform(0.4, 1.6), x + r, y + r), fill=random_color())
    return image.filter(ImageFilter.GaussianBlur(random.uniform(0, 1.5)))


def landscape():
    width, height = random.randint(200, 600), random.randint(150, 450)
    top, bottom = np.array(random_color()), np.array(random_color())
    fade = np.linspace(0, 1, height)[:, None, None]
    pixels = np.repeat((top * (1 - fade) + bottom * fade), width, axis=1)
    image = Image.fromarray(pixels.astype(np.uint8))
    draw = ImageDraw.Draw(image)
    for layer in range(random.randint(1, 4)):
        base = height * random.uniform(0.4, 0.9)
        xs = np.arange(0, width + 8, 8)
        ys = base + sum(
            random.uniform(5, 40) * np.sin(xs / random.uniform(15, 120) + random.uniform(0, 6))
            for _ in range(3)
        )
        outline = [(0, height), *zip(xs.tolist(), ys.tolist()), (width, height)]
        draw.polygon(outline, fill=random_color())
    return image


def text_page():
    image, draw, ink = canvas()
    y = random.randint(10, 40)
    if random.random() < 0.7:
        draw.text((24, y), phrase(2, 5), fill=ink, font=font(random.randint(24, 48)))
        y += 64
    size = random.randint(10, 22)
    while y < image.height - size:
        draw.text((24, y), phrase(4, 14), fill=ink, font=font(size))
        y += int(size * random.uniform(1.3, 2.2))
    return image


def logo():
    image, draw, _ = canvas()
    cx, cy = image.width / 2, image.height / 2
    for _ in range(random.randint(1, 4)):
        r = random.uniform(30, min(cx, cy))
        x, y = cx + random.uniform(-40, 40), cy + random.uniform(-40, 40)
        box = (x - r, y - r, x + r, y + r)
        shape = random.choice(["circle", "box", "round", "star", "ring"])
        color = random_color()
        if shape == "circle":
            draw.ellipse(box, fill=color)
        elif shape == "box":
            draw.rectangle(box, fill=color)
        elif shape == "round":
            draw.rounded_rectangle(box, r / 3, fill=color)
        elif shape == "ring":
            draw.ellipse(box, outline=color, width=random.randint(4, 30))
        else:
            points = random.randint(3, 8) * 2
            angles = np.linspace(0, 2 * np.pi, points, endpoint=False)
            radii = np.where(np.arange(points) % 2, r, r * random.uniform(0.3, 1))
            draw.polygon([(x + a * np.cos(t), y + a * np.sin(t)) for a, t in zip(radii, angles)], fill=color)
    if random.random() < 0.6:
        draw.text((cx, cy), phrase(1, 2), fill=random_color(), font=font(random.randint(24, 80)), anchor="mm")
    return image


def app_screen():
    """A made-up website: a top bar, some cards, pictures and lines of text."""
    image, draw, ink = canvas()
    draw.rectangle((0, 0, image.width, random.randint(20, 60)), fill=random_color())
    columns, rows = random.randint(1, 4), random.randint(1, 4)
    wide, tall = image.width / columns, (image.height - 70) / rows
    card = random_color() if random.random() < 0.3 else tuple(random.choice([[255] * 3, [240] * 3, [40] * 3]))
    for c in range(columns):
        for r in range(rows):
            x, y = c * wide + 8, 70 + r * tall + 8
            draw.rounded_rectangle((x, y, x + wide - 16, y + tall - 16), 8, fill=card, outline="#999999")
            if random.random() < 0.4 and wide > 60 and tall > 60:
                picture = random.choice([photo, cloudy, landscape])()
                image.paste(picture.resize((int(wide - 24), int(tall / 2))), (int(x + 4), int(y + 4)))
            draw.text((x + 10, y + tall * 0.6), phrase(1, 3), fill=ink, font=font(random.randint(10, 20)))
    return image


def table():
    image, draw, ink = canvas()
    columns, rows = random.randint(2, 7), random.randint(3, 14)
    wide, tall = image.width / columns, image.height / rows
    for r in range(rows):
        if r == 0 or (r % 2 and random.random() < 0.5):
            draw.rectangle((0, r * tall, image.width, (r + 1) * tall), fill=random_color() if r == 0 else "#dddddd")
        draw.line((0, r * tall, image.width, r * tall), fill="#888888")
        for c in range(columns):
            word = phrase(1, 1) if c == 0 or r == 0 else str(random.randint(0, 9999))
            draw.text((c * wide + 8, r * tall + 4), word, fill=ink, font=font(14))
    return image


def diagram():
    """Boxes joined by lines, like a flowchart."""
    image, draw, ink = canvas()
    spots = [
        (random.uniform(0.1, 0.9) * image.width, random.uniform(0.1, 0.9) * image.height)
        for _ in range(random.randint(3, 9))
    ]
    for start, end in zip(spots, spots[1:]):
        draw.line((*start, *end), fill=ink, width=random.randint(1, 4))
    for x, y in spots:
        w, h = random.randint(30, 80), random.randint(16, 40)
        shape = random.choice([draw.rectangle, draw.ellipse])
        shape((x - w, y - h, x + w, y + h), fill=random_color(), outline=ink)
        draw.text((x, y), phrase(1, 1), fill=ink, font=font(13), anchor="mm")
    return image


NOT_CHARTS = [photo, photo, cloudy, cloudy, landscape, text_page, logo, app_screen, app_screen, table, diagram]


# ---- Putting it together ----


def on_a_page(chart):
    """Put a chart inside a class slide or a web page, with words around it."""
    share = random.uniform(0.45, 0.85)
    width, height = int(chart.width / share), int(chart.height / random.uniform(0.45, 0.85))
    light = random.random() < 0.8
    page = Image.new("RGB", (width, height), random.choice(["#ffffff", "#f4f4f0", "#fdf6e3"]) if light else "#202124")
    draw = ImageDraw.Draw(page)
    ink = "#222222" if light else "#eeeeee"
    size = max(9, height // random.randint(22, 40))
    for x in range(10, width, random.randint(width // 3, width)):  # columns of text
        for y in range(size, height, int(size * random.uniform(1.4, 2.4))):
            if random.random() < 0.8:
                draw.text((x, y), phrase(3, 8), fill=ink, font=font(size))
    if random.random() < 0.6:
        bar = int(height * random.uniform(0.06, 0.16))
        draw.rectangle((0, 0, width, bar), fill=random_color())
        draw.text((20, bar / 2), phrase(2, 4), fill="white", font=font(max(10, bar // 2)), anchor="lm")
    page.paste(chart, (random.randint(0, width - chart.width), random.randint(0, height - chart.height)))
    return page


def wear_and_tear(image):
    """The small changes pictures pick up on real websites."""
    if random.random() < 0.3:  # cropped a little
        w, h = image.size
        edge = lambda length: random.uniform(0, 0.06) * length
        image = image.crop((int(edge(w)), int(edge(h)), int(w - edge(w)), int(h - edge(h))))
    if random.random() < 0.2:  # saved small, then stretched
        shrink = random.uniform(0.35, 0.8)
        image = image.resize((int(image.width * shrink) + 1, int(image.height * shrink) + 1))
    if random.random() < 0.4:  # saved as a JPEG
        file = io.BytesIO()
        image.save(file, "JPEG", quality=random.randint(25, 90))
        image = Image.open(file).convert("RGB")
    return image


def make_one(job):
    label, seed = job
    random.seed(seed)
    np.random.seed(seed)
    kind = LABELS[label]
    image = make_chart(kind) if kind in DRAW else random.choice(NOT_CHARTS)()
    if kind in DRAW and random.random() < 0.25:
        image = on_a_page(image)
    return prepare(wear_and_tear(image)), label


def main():
    per_label = int(sys.argv[1]) if len(sys.argv) > 1 else 4000
    jobs = [(label, label * 1_000_000 + i) for label in range(len(LABELS)) for i in range(per_label)]
    random.Random(0).shuffle(jobs)
    with Pool() as pool:
        results = pool.map(make_one, jobs, chunksize=50)
    pictures = np.stack([picture for picture, _ in results])
    labels = np.array([label for _, label in results])
    DATA.mkdir(exist_ok=True)
    np.savez(DATA / "train.npz", pictures=pictures, labels=labels)

    # A page of examples, to check by eye.
    sheet = Image.new("RGB", (12 * 132, len(LABELS) * 2 * 132), "#888888")
    for label in range(len(LABELS)):
        for i, picture in enumerate(pictures[labels == label][:24]):
            spot = (i % 12 * 132 + 2, (label * 2 + i // 12) * 132 + 2)
            sheet.paste(Image.fromarray(picture), spot)
    sheet.save(DATA / "examples.png")
    print(f"Made {len(pictures)} pictures in {DATA}")


if __name__ == "__main__":
    main()
