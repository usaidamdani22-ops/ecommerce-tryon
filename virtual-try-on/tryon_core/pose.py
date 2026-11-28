import numpy as np
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision as mp_vision

from .utils import ensure_pose_model


def create_landmarker(variant="full", video=False, log=print):
    """PoseLandmarker banao. video=True -> live camera, False -> single photo."""
    path = ensure_pose_model(variant, log)
    # buffer se load karte hain taake folder path mein Urdu/Hindi/space ho to bhi chale
    opts = mp_vision.PoseLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_buffer=path.read_bytes()),
        running_mode=mp_vision.RunningMode.VIDEO if video else mp_vision.RunningMode.IMAGE,
        num_poses=1,
        min_pose_detection_confidence=0.5,
        min_pose_presence_confidence=0.5,
        min_tracking_confidence=0.5)
    return mp_vision.PoseLandmarker.create_from_options(opts)


def to_mp_image(rgb_array):
    return mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb_array))


def vis(landmark):
    v = getattr(landmark, "visibility", None)
    return 1.0 if v is None else v
