"""Offline foundation for the Muse Glimmer benchmark."""
import json
from importlib.resources import files


def profile():
    return json.loads(files(__name__).joinpath("profile.json").read_text())
