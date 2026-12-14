"""Trains the chart-type classifier and saves it for the backend.

    python training/make_data.py && python training/make_test.py
    python training/train.py
"""

import numpy as np
import torch
from torch import nn

from shared import DATA, LABELS, MODEL_FILE, SURE_NOT_A_CHART

EPOCHS = 30
BATCH = 128
FILTERS = [24, 48, 96, 128]
NOT_A_CHART = LABELS.index("not_a_chart")
DEVICE = "mps" if torch.backends.mps.is_available() else "cpu"


class ChartNet(nn.Module):
    """Four layers of filters, each looking at bigger shapes than the last."""

    def __init__(self):
        super().__init__()
        self.convs = nn.ModuleList()
        self.norms = nn.ModuleList()
        before = 3
        for filters in FILTERS:
            self.convs.append(nn.Conv2d(before, filters, 3, stride=2, padding=1))
            self.norms.append(nn.BatchNorm2d(filters))
            before = filters
        self.drop = nn.Dropout(0.3)
        self.final = nn.Linear(before * 2, len(LABELS))

    def forward(self, x):
        for conv, norm in zip(self.convs, self.norms):
            x = torch.relu(norm(conv(x)))
        features = torch.cat([x.mean((2, 3)), x.amax((2, 3))], 1)
        return self.final(self.drop(features))


def load(name):
    with np.load(DATA / f"{name}.npz") as file:
        pictures = torch.from_numpy(file["pictures"]).permute(0, 3, 1, 2)
        return pictures, torch.from_numpy(file["labels"]).long()


def to_input(pictures):
    return pictures.to(DEVICE).float() / 127.5 - 1


def shake_up(x):
    """Change colors and flip some pictures, so the model has to learn shapes."""
    count = len(x)
    x = x[:, torch.randperm(3)]
    negative = torch.rand(count, 1, 1, 1, device=DEVICE) < 0.15  # like dark mode
    x = torch.where(negative, -x, x)
    contrast = torch.empty(count, 1, 1, 1, device=DEVICE).uniform_(0.6, 1.2)
    brightness = torch.empty(count, 1, 1, 1, device=DEVICE).uniform_(-0.2, 0.2)
    x = x * contrast + brightness
    if torch.rand(1) < 0.3:
        x = x.flip(3)
    return x.clamp(-1, 1)


@torch.no_grad()
def predict(model, pictures):
    model.eval()
    parts = [model(to_input(p)).softmax(1).cpu() for p in pictures.split(256)]
    return torch.cat(parts)


def report(name, chances, labels):
    guesses = chances.argmax(1)
    print(f"\n{name}: {(guesses == labels).float().mean():.1%} right out of {len(labels)}")
    for i, label in enumerate(LABELS):
        mine = guesses[labels == i]
        if not len(mine):
            continue
        counts = torch.bincount(mine, minlength=len(LABELS)).tolist()
        wrong = {LABELS[j]: n for j, n in enumerate(counts) if j != i and n}
        print(f"  {label:12} {counts[i] / len(mine):6.1%}   mistaken for: {wrong or 'nothing'}")


def save(model):
    """Write the weights as plain arrays, so the backend doesn't need PyTorch."""
    model = model.cpu().eval()
    arrays = {"layers": np.array(len(FILTERS))}
    for i, (conv, norm) in enumerate(zip(model.convs, model.norms)):
        # Once trained, the normalizing step is just a multiply and an add, so it can
        # be folded into the layer before it.
        scale = norm.weight / torch.sqrt(norm.running_var + norm.eps)
        weights = conv.weight * scale[:, None, None, None]
        bias = (conv.bias - norm.running_mean) * scale + norm.bias
        arrays[f"weights{i}"] = weights.detach().numpy().astype(np.float32)
        arrays[f"bias{i}"] = bias.detach().numpy().astype(np.float32)
    arrays["final_weights"] = model.final.weight.detach().numpy().astype(np.float32)
    arrays["final_bias"] = model.final.bias.detach().numpy().astype(np.float32)
    np.savez_compressed(MODEL_FILE, **arrays)
    print(f"\nSaved {MODEL_FILE.name}, {MODEL_FILE.stat().st_size / 1024:.0f} KB")


def main():
    torch.manual_seed(0)
    pictures, labels = load("train")
    held_back = len(pictures) // 10  # never trained on, to watch for memorizing
    train_x, train_y = pictures[held_back:], labels[held_back:]

    model = ChartNet().to(DEVICE)
    optimizer = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=0.02)
    steps = EPOCHS * (len(train_x) // BATCH + 1)
    schedule = torch.optim.lr_scheduler.OneCycleLR(optimizer, 4e-3, total_steps=steps)
    loss_of = nn.CrossEntropyLoss(label_smoothing=0.05)

    for epoch in range(EPOCHS):
        model.train()
        total = 0.0
        for batch in torch.randperm(len(train_x)).split(BATCH):
            loss = loss_of(model(shake_up(to_input(train_x[batch]))), train_y[batch].to(DEVICE))
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            schedule.step()
            total += loss.item() * len(batch)
        if epoch % 5 == 4:
            right = (predict(model, pictures[:held_back]).argmax(1) == labels[:held_back]).float().mean()
            print(f"epoch {epoch + 1}: loss {total / len(train_x):.3f}, held-back pictures {right:.1%}")

    report("Held-back pictures", predict(model, pictures[:held_back]), labels[:held_back])
    test_x, test_y = load("test")
    chances = predict(model, test_x)
    report("Test pictures, drawn by other code", chances, test_y)
    slides_x, slides_y = load("slides")
    slide_chances = predict(model, slides_x)
    report("Charts inside slides", slide_chances, slides_y)

    # What the backend does with it: skip Gemini only when the model is very sure.
    stopped = torch.cat([chances, slide_chances])[:, NOT_A_CHART] >= SURE_NOT_A_CHART
    real_chart = torch.cat([test_y, slides_y]) != NOT_A_CHART
    print(f"\nWhen at least {SURE_NOT_A_CHART:.0%} sure it's not a chart:")
    print(f"  charts wrongly turned away: {(stopped & real_chart).sum()} of {real_chart.sum()}")
    print(f"  other pictures stopped: {stopped[~real_chart].float().mean():.1%}")
    save(model)


if __name__ == "__main__":
    main()
