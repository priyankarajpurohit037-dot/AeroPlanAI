VEHICLE_CLASSES = {
    "car",
    "truck",
    "bus",
    "motorcycle",
    "bicycle",
    "vehicle",
}

PERSON_CLASSES = {
    "person",
}

INDOOR_CLASSES = {
    "chair", "couch", "sofa", "bed", "dining table", "toilet", "tv", "laptop",
    "mouse", "remote", "keyboard", "cell phone", "microwave", "oven",
    "toaster", "sink", "refrigerator", "book", "clock", "vase",
    "scissors", "teddy bear", "hair drier", "toothbrush", "bottle", "cup",
    "bowl", "fork", "knife", "spoon", "potted plant", "desk",
}

BENIGN_CLASSES = VEHICLE_CLASSES | PERSON_CLASSES | INDOOR_CLASSES | {
    "traffic light",
    "stop sign",
    "parking meter",
    "bench",
    "backpack",
    "handbag",
    "umbrella",
    "suitcase",
}

EMERGENCY_CLASSES = {
    "fire",
    "smoke",
    "flood",
    "road_accident",
    "collapsed_building",
    "fallen_tree",
    "blocked_road",
    "crowd_hazard",
    "structural_collapse",
    "obstruction",
}

DISASTER_CLASSES = [
    "fire",
    "smoke",
    "flood",
    "road_accident",
    "collapsed_building",
    "fallen_tree",
    "blocked_road",
    "crowd_hazard",
    "vehicle",
    "person",
]

# Maps raw label -> emergency_type used across agents/DB
LABEL_TO_EMERGENCY_TYPE = {
    "fire": "fire",
    "smoke": "fire",
    "flood": "flood",
    "road_accident": "road_accident",
    "accident": "road_accident",
    "collapsed_building": "structural_collapse",
    "structural_collapse": "structural_collapse",
    "fallen_tree": "obstruction",
    "blocked_road": "obstruction",
    "obstruction": "obstruction",
    "crowd": "crowd_hazard",
    "crowd_hazard": "crowd_hazard",
}


def normalize_label(label: str) -> str:
    """Normalizes raw detector labels into standardized category names."""
    lbl = label.lower().strip().replace(" ", "_")
    if lbl in VEHICLE_CLASSES:
        return lbl
    if lbl in PERSON_CLASSES:
        return "person"
    return lbl


def is_benign_class(label: str) -> bool:
    """Returns True if the label represents an everyday, non-emergency object."""
    lbl = label.lower().strip()
    return lbl in BENIGN_CLASSES or lbl in VEHICLE_CLASSES or lbl in PERSON_CLASSES


def is_emergency_class(label: str) -> bool:
    """Returns True if the label directly represents an emergency hazard."""
    lbl = label.lower().strip()
    return lbl in EMERGENCY_CLASSES or lbl in LABEL_TO_EMERGENCY_TYPE


def is_indoor_class(label: str) -> bool:
    """Returns True if the label represents an everyday indoor object/furniture."""
    lbl = label.lower().strip().replace(" ", "_")
    return lbl in INDOOR_CLASSES or label.lower().strip() in INDOOR_CLASSES

