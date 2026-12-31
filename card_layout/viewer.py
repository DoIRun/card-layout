"""Build an offline report using the rectified surface and normalized crops."""
from base64 import b64encode
from importlib.resources import files
import json

import cv2
from .imaging import png


def render(result):
    ok, preview = cv2.imencode(".jpg", result.board, [cv2.IMWRITE_JPEG_QUALITY, 93])
    if not ok:
        raise ValueError("Could not encode the board preview.")
    payload = dict(result.placements, board=b64encode(preview).decode("ascii"),
                   images={name: b64encode(png(img)).decode("ascii") for name, img in result.crops.items()})
    template = files("card_layout").joinpath("viewer.html").read_text(encoding="utf-8")
    return template.replace("__DATA__", json.dumps(payload, ensure_ascii=True).replace("<", r"\u003c"))
