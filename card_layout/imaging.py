"""Local image codecs and perspective warps. All images use OpenCV BGR order."""
import cv2
import numpy as np


def load_photo(data):
    if not data.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")):
        raise ValueError("Expected JPEG or PNG bytes.")
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if image is None or min(image.shape[:2]) < 2:
        raise ValueError("Could not decode the image.")
    return image


def png(image):
    ok, contents = cv2.imencode(".png", image, [cv2.IMWRITE_PNG_COMPRESSION, 2])
    if not ok:
        raise ValueError("PNG encoding failed.")
    return contents.tobytes()


def warp(image, lens, transform, size):
    """Sample the original once so undistorted edges outside the input canvas survive."""
    if lens is None:
        return cv2.warpPerspective(image, transform, tuple(size))
    k = np.asarray(lens["matrix"], float)
    d = np.asarray(lens["distortion"], float)
    # (H K)^-1 maps board pixels to undistorted camera rays. OpenCV then
    # applies the lens distortion to find each sample in the original frame.
    maps = cv2.initUndistortRectifyMap(k, d, np.eye(3), transform @ k, tuple(size), cv2.CV_16SC2)
    return cv2.remap(image, *maps, interpolation=cv2.INTER_LINEAR)


def rectify(image, layout):
    size = layout["size"]
    if min(size) < 16 or max(size) > 8192 or size[0]*size[1] > 40_000_000:
        raise ValueError("Board size outside output limits. Check tile scale or lower pixels per mm.")
    return warp(image, layout["lens"], np.array(layout["calibration"]["image_to_board_px"]), size)


def crop_card(board, corners, ratio, width=125):
    height = round(width / ratio)
    target = np.float32([[0, 0], [width-1, 0], [width-1, height-1], [0, height-1]])
    warp = cv2.getPerspectiveTransform(np.float32(corners), target)
    return cv2.warpPerspective(board, warp, (width, height))
