"""Evaluate a saved satellite scene classifier checkpoint."""

from __future__ import annotations

import argparse
from pathlib import Path

import torch
from sklearn.metrics import classification_report, confusion_matrix

from .data import build_loaders, load_config
from .model import build_model


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate the satellite scene classifier.")
    parser.add_argument("--config", default="config.json")
    parser.add_argument("--checkpoint", default="checkpoints/best.pt")
    args = parser.parse_args()

    config = load_config(args.config)
    checkpoint_path = Path(args.checkpoint)
    if not checkpoint_path.exists():
        raise SystemExit(f"Checkpoint not found: {checkpoint_path}")
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    _, val_loader, classes = build_loaders(config)
    model = build_model(len(classes)).to(device)
    checkpoint = torch.load(checkpoint_path, map_location=device)
    model.load_state_dict(checkpoint["state_dict"])
    model.eval()

    predictions: list[int] = []
    labels_all: list[int] = []
    with torch.no_grad():
        for images, labels in val_loader:
            logits = model(images.to(device))
            predictions.extend(logits.argmax(dim=1).cpu().tolist())
            labels_all.extend(labels.tolist())

    print(classification_report(labels_all, predictions, target_names=classes, zero_division=0))
    print("confusion matrix:")
    print(confusion_matrix(labels_all, predictions))


if __name__ == "__main__":
    main()
