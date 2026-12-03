"""Dataset and DataLoader helpers for the satellite scene classifier."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from torch.utils.data import DataLoader
from torchvision import datasets, transforms

DEFAULTS: dict[str, Any] = {
    "data_dir": "data",
    "checkpoint_dir": "checkpoints",
    "image_size": 64,
    "batch_size": 32,
    "epochs": 5,
    "learning_rate": 0.0003,
    "num_workers": 0,
    "seed": 7,
}


def load_config(path: str | Path) -> dict[str, Any]:
    config = dict(DEFAULTS)
    config_path = Path(path)
    if not config_path.exists():
        raise SystemExit(f"Config file not found: {config_path}")
    config.update(json.loads(config_path.read_text(encoding="utf-8")))
    return config


def build_transforms(image_size: int) -> transforms.Compose:
    """Resize and normalise only; augmentation is a known gap in this demo."""
    return transforms.Compose(
        [
            transforms.Resize((image_size, image_size)),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
        ]
    )


def build_datasets(config: dict[str, Any]) -> tuple[datasets.ImageFolder, datasets.ImageFolder]:
    data_dir = Path(config["data_dir"])
    train_dir = data_dir / "train"
    val_dir = data_dir / "val"
    if not train_dir.is_dir():
        raise SystemExit(f"Training directory not found: {train_dir}")
    if not val_dir.is_dir():
        raise SystemExit(f"Validation directory not found: {val_dir}")
    transform = build_transforms(int(config["image_size"]))
    train_set = datasets.ImageFolder(train_dir, transform=transform)
    val_set = datasets.ImageFolder(val_dir, transform=transform)
    if train_set.classes != val_set.classes:
        raise SystemExit("train/ and val/ must contain the same class folders")
    return train_set, val_set


def build_loaders(
    config: dict[str, Any],
) -> tuple[DataLoader, DataLoader, list[str]]:
    train_set, val_set = build_datasets(config)
    train_loader = DataLoader(
        train_set,
        batch_size=int(config["batch_size"]),
        shuffle=True,
        num_workers=int(config["num_workers"]),
    )
    val_loader = DataLoader(
        val_set,
        batch_size=int(config["batch_size"]),
        shuffle=False,
        num_workers=int(config["num_workers"]),
    )
    return train_loader, val_loader, train_set.classes
