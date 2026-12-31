"""Stdin bridge for the Node import. Options occupy one JSON line, followed by image bytes."""
from base64 import b64encode
import json
import sys

import cv2

from . import analyze, markers
from .imaging import png


def encode(image):
    return b64encode(png(image)).decode("ascii")


def main():
    try:
        header = json.loads(sys.stdin.buffer.readline())
        image = sys.stdin.buffer.read()
        if header["action"] == "markers":
            result = markers(image)
        elif header["action"] == "analyze":
            layout = analyze(image, **header["options"])
            result = dict(placements=layout.placements, layout=layout.layout)
            if header["images"]:
                result["board"] = encode(layout.board)
                result["crops"] = {key: encode(crop) for key, crop in layout.crops.items()}
        else:
            raise ValueError("Unknown action.")
        print(json.dumps(result, allow_nan=False, separators=(",", ":")))
    except (KeyError, TypeError, ValueError, cv2.error) as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
