"""The envelope: one HTML file a guest keeps, which seals letters to this house on their own device."""

from pathlib import Path

TEMPLATE = Path(__file__).with_name("envelope.html")


def drop_address(porter):
    return f"http://{porter['address']}/b/{porter['drop']}"


def page(house, key):
    """The file for this key, or None while no porter works for the house."""
    porter = house.kept["porter"]
    if not porter:
        return None
    text = TEMPLATE.read_text()
    for name, value in (("%DROP%", drop_address(porter)), ("%BOX%", porter["box"]), ("%PROOF%", key["letter"])):
        text = text.replace(name, value)
    return text
