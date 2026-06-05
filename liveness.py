"""
liveness.py — Eye-blink liveness detection (anti-spoofing)

How it works:
  1. Uses OpenCV's built-in eye cascade to detect both eyes in the face ROI.
  2. Tracks whether eyes are "open" or "closed" across frames.
  3. A real person will blink naturally; a printed photo/screen never blinks.
  4. Requires at least MIN_BLINKS blinks within WINDOW_FRAMES frames to pass.

No dlib / shape predictor required — pure OpenCV.
"""

import cv2
import os
import numpy as np
from collections import deque

# Eye cascades (bundled with OpenCV)
EYE_CASCADE   = cv2.CascadeClassifier(cv2.data.haarcascades +
                                       "haarcascade_eye.xml")
EAR_THRESHOLD = 0.25      # eye area ratio below which eye is "closed"
MIN_BLINKS    = 2          # blinks required to pass liveness
WINDOW_FRAMES = 90         # frames to observe (~3 sec @ 30 fps)


class LivenessChecker:
    """One instance per recognition session."""

    def __init__(self):
        self.reset()

    def reset(self):
        self._frame_count  = 0
        self._blink_count  = 0
        self._eye_was_open = True   # state machine
        self._passed       = False
        self._history      = deque(maxlen=WINDOW_FRAMES)

    @property
    def passed(self) -> bool:
        return self._passed

    @property
    def blink_count(self) -> int:
        return self._blink_count

    def check(self, gray_face: np.ndarray) -> str:
        """
        Feed each frame's gray face ROI.
        Returns: 'LIVE' | 'CHECKING' | 'SPOOF'
        """
        if self._passed:
            return "LIVE"

        self._frame_count += 1
        eyes_open = self._eyes_open(gray_face)
        self._history.append(eyes_open)

        # Blink = transition open → closed → open
        if self._eye_was_open and not eyes_open:
            self._eye_was_open = False
        elif not self._eye_was_open and eyes_open:
            self._blink_count += 1
            self._eye_was_open = True

        if self._blink_count >= MIN_BLINKS:
            self._passed = True
            return "LIVE"

        if self._frame_count >= WINDOW_FRAMES:
            return "SPOOF"

        return "CHECKING"

    def _eyes_open(self, gray_face: np.ndarray) -> bool:
        """True if at least one eye detected (= open)."""
        eyes = EYE_CASCADE.detectMultiScale(
            gray_face, scaleFactor=1.1, minNeighbors=5,
            minSize=(20, 20)
        )
        return len(eyes) >= 1
