"""Locate and normalize cards from image bytes without a camera or network."""
from .analysis import Analysis, analyze
from .geometry import FAMILY, find_markers
from .imaging import load_photo
from .metrics import describe_marker


def markers(data: bytes):
    """Decode marker IDs even when there are insufficient tiles to fit a plane."""
    image = load_photo(data)
    size = list(image.shape[1::-1])
    tags, rejected = find_markers(image)
    return dict(dictionary=FAMILY, image_size=size, rejected_count=len(rejected),
                markers=[describe_marker(i, q, size) for i, q in tags])


__all__ = ["Analysis", "analyze", "markers"]
