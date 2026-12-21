"""
STEP 1 of the pipeline: PERCEPTION
Turns the text description of a frame into structured objects.

Example:
  "Blue Ford F150 truck entering the garage"
  -> [{"type": "vehicle", "kind": "truck", "label": "blue Ford F150 truck", "action": "entering"}]

In a real system this step would be a vision model (YOLO / a VLM) looking at the
actual image. Because the assignment gives us text frames, we use simple keyword
matching. The rest of the pipeline does not care how the objects were found.
"""
import re

COLORS = ["blue", "red", "white", "black", "grey", "gray", "silver", "green", "yellow", "brown", "dark"]
VEHICLE_WORDS = {"truck": "truck", "pickup": "truck", "car": "car", "van": "van", "motorcycle": "motorcycle", "bike": "motorcycle"}
PERSON_WORDS = ["person", "man", "woman", "people"]
ANIMAL_WORDS = ["dog", "cat", "deer"]
HAZARD_WORDS = ["smoke", "fire", "flames"]
MAKES = {"ford": "Ford", "toyota": "Toyota", "honda": "Honda"}
MODELS = {"f150": "F150", "camry": "Camry", "civic": "Civic", "suv": "SUV"}
ACTIONS = ["entering", "leaving", "parked", "stopped", "standing", "climbing", "running",
           "walking", "jogging", "carrying", "getting out", "looking", "grazing", "playing"]


def find_first(words, text):
    """Return the first word from `words` that appears in `text` (whole word), else None."""
    for w in words:
        if re.search(rf"\b{w}\b", text):
            return w
    return None


def describe_object(part):
    """Look at one piece of the description and return one object dict (or None)."""
    text = part.lower()
    color = find_first(COLORS, text)
    action = find_first(ACTIONS, text)

    hazard = find_first(HAZARD_WORDS, text)
    if hazard:
        return {"type": "hazard", "kind": hazard, "label": hazard, "action": action}

    # People are checked BEFORE vehicles, so that
    # "person getting out of the car" is a person, not a car.
    if find_first(PERSON_WORDS, text):
        # clothing helps us tell people apart: "person in dark hoodie"
        clothing = re.search(r"\bin (?:a |an )?(\w+ (?:hoodie|jacket|shirt|uniform|coat))", text)
        label = f"person in {clothing.group(1)}" if clothing else "person"
        return {"type": "person", "kind": "person", "label": label, "action": action}

    vehicle = find_first(VEHICLE_WORDS, text)
    if vehicle:
        kind = VEHICLE_WORDS[vehicle]
        make = MAKES.get(find_first(MAKES, text))
        model = MODELS.get(find_first(MODELS, text))
        # e.g. "blue Ford F150 truck" - words that were not found are skipped
        label = " ".join(w for w in [color, make, model, kind] if w)
        return {"type": "vehicle", "kind": kind, "label": label, "action": action}

    animal = find_first(ANIMAL_WORDS, text)
    if animal:
        return {"type": "animal", "kind": animal, "label": animal, "action": action}

    return None  # nothing interesting (e.g. "Driveway empty")


def detect_objects(description):
    """A frame can show several things, separated by ';'. Detect each of them."""
    objects = []
    for part in description.split(";"):
        obj = describe_object(part)
        if obj:
            objects.append(obj)
    return objects
