"""Draw a simple test gauge for trying the box without a real dial photo.

    python make_test_dial.py 62 test_dial.jpg     # needle at 62 % of the scale
    python make_test_dial.py 90 test_hot.jpg      # 90 % -> oil_temp 108 °C with box_config.json: above the limit
"""
import math
import sys

import cv2
import numpy as np


def draw(percent, path):
    img = np.full((640, 640, 3), 235, np.uint8)
    c, r = (320, 330), 220
    cv2.circle(img, c, r + 18, (60, 60, 60), 14)                       # bezel
    cv2.circle(img, c, r, (250, 250, 250), -1)                         # face
    for i in range(11):                                                # 270° scale, 0 to 100
        a = math.radians(225 - 27 * i)
        p = lambda d: (int(c[0] + d * math.cos(a)), int(c[1] - d * math.sin(a)))
        cv2.line(img, p(r - 10), p(r - 40), (20, 20, 20), 4)
        x, y = p(r - 75)
        cv2.putText(img, str(i * 10), (x - 18, y + 10), cv2.FONT_HERSHEY_SIMPLEX, .8, (20, 20, 20), 2)
    a = math.radians(225 - 270 * percent / 100)
    cv2.line(img, c, (int(c[0] + (r - 30) * math.cos(a)), int(c[1] - (r - 30) * math.sin(a))), (30, 30, 200), 7)
    cv2.circle(img, c, 16, (30, 30, 30), -1)
    cv2.imwrite(path, img)
    print(f"Saved {path} (needle at {percent:g} %)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    draw(float(sys.argv[1]), sys.argv[2])
