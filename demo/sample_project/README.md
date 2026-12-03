# Satellite Scene Classifier

A deliberately small PyTorch project used by the ResearchBridge demo. It
classifies 64x64 satellite image patches into land-use classes such as
`forest`, `river`, `residential` and `industrial`.

This is a demo project, not a production classifier. It exists so
`analyse_project` and `suggest_improvements` have real, readable code to work
with.

## Stack

- Python 3.11+
- PyTorch and torchvision
- Pillow
- scikit-learn (evaluation report only)

## Data layout

The loader expects an ImageFolder layout:

```text
data/
  train/
    forest/*.png
    river/*.png
    residential/*.png
    industrial/*.png
  val/
    forest/*.png
    ...
```

Any folder names are accepted; the class list is inferred from `train/`.

## Train

```powershell
python -m src.train --config config.json
```

The default run fine-tunes a ResNet-18 for a few epochs on CPU. Checkpoints are
written to `checkpoints/best.pt`.

## Evaluate

```powershell
python -m src.evaluate --config config.json --checkpoint checkpoints/best.pt
```

## Known gaps

- Missing data augmentation: images are only resized and normalised.
- Missing held-out test split: the validation split doubles as the test split.
- Missing class-imbalance handling, although `industrial` patches are rare.
- Missing experiment tracking and seed sweeps; one run is reported.
- Missing inference export, so the model cannot yet be served from an API.

## Limitations

The sample data is tiny and the reported accuracy is not meaningful. Treat the
numbers as a pipeline check, not a research result.
