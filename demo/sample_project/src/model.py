"""Model factory for the satellite scene classifier."""

from __future__ import annotations

import torch.nn as nn
from torchvision.models import resnet18


def build_model(num_classes: int) -> nn.Module:
    """Return a ResNet-18 with a fresh classification head.

    Weights start from scratch so the demo runs without network access. A real
    project would usually start from ImageNet weights instead.
    """
    model = resnet18(weights=None)
    model.fc = nn.Linear(model.fc.in_features, num_classes)
    return model
