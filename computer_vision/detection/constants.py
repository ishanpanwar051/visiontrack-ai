"""Canonical COCO class definitions supported by VisionTrack AI."""

from __future__ import annotations

# Exact 15 classes requested by VisionTrack AI specification mapped to COCO class IDs.
SUPPORTED_CLASSES: dict[int, str] = {
    0: "person",
    1: "bicycle",
    2: "car",
    3: "motorcycle",
    5: "bus",
    6: "train",
    7: "truck",
    9: "traffic light",
    15: "cat",
    16: "dog",
    24: "backpack",
    26: "handbag",
    39: "bottle",
    56: "chair",
    63: "laptop",
    67: "cell phone",
}

DISPLAY_NAMES: dict[str, str] = {
    "person": "Person",
    "bicycle": "Bicycle",
    "car": "Car",
    "motorcycle": "Motorcycle",
    "bus": "Bus",
    "train": "Train",
    "truck": "Truck",
    "traffic light": "Traffic light",
    "cat": "Cat",
    "dog": "Dog",
    "backpack": "Backpack",
    "handbag": "Handbag",
    "bottle": "Bottle",
    "chair": "Chair",
    "laptop": "Laptop",
    "cell phone": "Mobile phone",
}

NAME_TO_CLASS_ID: dict[str, int] = {name: cid for cid, name in SUPPORTED_CLASSES.items()}
NAME_TO_CLASS_ID["mobile phone"] = 67

VEHICLE_CLASSES: frozenset[str] = frozenset({"car", "motorcycle", "bus", "truck", "bicycle"})
COUNTABLE_CLASSES: frozenset[str] = frozenset(
    {"person", "car", "motorcycle", "bus", "truck", "bicycle"}
)
PERSON_CLASS = "person"

# BGR colors for crisp enterprise overlays
CLASS_COLORS_BGR: dict[str, tuple[int, int, int]] = {
    "person": (94, 212, 134),
    "car": (246, 179, 56),
    "motorcycle": (86, 180, 233),
    "bicycle": (180, 215, 76),
    "bus": (66, 153, 255),
    "truck": (99, 132, 255),
    "train": (196, 150, 255),
    "traffic light": (64, 210, 250),
    "dog": (160, 196, 255),
    "cat": (190, 175, 255),
    "chair": (180, 185, 195),
    "backpack": (130, 200, 220),
    "handbag": (150, 210, 255),
    "bottle": (210, 190, 140),
    "laptop": (220, 180, 100),
    "cell phone": (215, 160, 225),
}


def resolve_class_ids(class_names: list[str] | None) -> list[int]:
    """Resolve user-supplied class names (case-insensitive) to COCO IDs."""
    if not class_names:
        return list(SUPPORTED_CLASSES.keys())
    resolved: list[int] = []
    for name in class_names:
        key = name.strip().lower()
        if key in NAME_TO_CLASS_ID:
            cid = NAME_TO_CLASS_ID[key]
            if cid not in resolved:
                resolved.append(cid)
    return resolved or list(SUPPORTED_CLASSES.keys())


def display_name(class_name: str) -> str:
    return DISPLAY_NAMES.get(class_name.lower(), class_name.title())
