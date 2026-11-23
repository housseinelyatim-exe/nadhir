# Nadhir · Computer Vision module

Reads **analog dials** and **alarm lamps** from an image and returns a JSON in the format expected by the Nadhir dashboard.

This is the vision part (Group 3) of the Nadhir Phase 3 prototype: an image goes in, a reading with a confidence score and a status comes out. It runs on a laptop with no camera installed on site (test images replace the camera).

## How it works

Three small YOLOv8n detectors and a little geometry:

| Model | File | Classes | Role |
|---|---|---|---|
| **G** | `models/G.pt` | `gauge` | Finds the dial in the image |
| **K** | `models/K.pt` | `center`, `tip`, `min`, `max` | Places 4 points on the cropped dial |
| **B** | `models/B.pt` | `lamp_off`, `lamp_on` | Tells whether a lamp is on or off (no colour) |

**Dial reading**

1. G finds the dial and the image is cropped with a 10 % margin.
2. Image quality is checked (too dark, too bright or too blurry: rejected).
3. K finds the centre, the needle tip, the start (`min`) and the end (`max`) of the scale.
4. The needle angle is measured from the centre (clockwise on screen). Position on the scale = angle from `min` to the tip divided by the angle from `min` to `max`.
5. `value = vmin + position × (vmax − vmin)`, where `vmin` and `vmax` come from the calibration of that dial.
6. If K does not find all four points, an OpenCV fallback (Hough line through the centre) is used. Its confidence is reduced by 30 % and the status cannot be `OK`.

**Lamp reading**: B runs on the whole image and gives `on` / `off` with a confidence.

## Output format

```json
{
  "timestamp": "2026-11-20T02:14:05Z",
  "site_id": "site-01",
  "dials": [
    {"dial_id": "oil_temp", "value": 87.5, "unit": "°C",
     "confidence": 0.82, "status": "OK", "message": ""}
  ],
  "lamps": [
    {"lamp_id": "alarm_red", "state": "on", "confidence": 0.90, "status": "OK"}
  ]
}
```

Rules:

- `status` is `OK`, `UNCERTAIN` or `REJECTED`.
- An unreadable dial is `REJECTED`: `value` is `null` and `message` is `"check needed"`. **A value is never invented.** A configured dial that is not detected is also `REJECTED`.
- Dial status: `OK` if confidence ≥ 0.6, four points found and the needle is inside the scale; `UNCERTAIN` if confidence ≥ 0.3 (or needle outside the scale, or fallback method); otherwise `REJECTED`. The dial confidence is the mean of the confidences of G and of the four points.
- Lamp status: `OK` if confidence ≥ 0.5, `UNCERTAIN` if ≥ 0.3. A configured lamp that is not detected has `state: null` and `REJECTED` ("not seen" is not "off").
- **Not in this output:** `siren` and `system_state` (audio / decision modules) and the lamp `color` field (this module detects on/off only; the dashboard team must confirm that `color` may be absent).

## Repository layout

```
vision/
├── README.md
├── requirements.txt
├── notebooks/
│   ├── 01_check_datasets.ipynb     # download + visual check of the datasets
│   ├── 02_merge_datasets.ipynb     # class remapping, G / K / B datasets
│   ├── 03_train_eval.ipynb         # YOLOv8n training + evaluation + export
│   └── 04_final_reader.ipynb       # builds and tests nadhir_reader.py
├── src/
│   └── nadhir_reader.py            # the reader (reference copy)
├── models/
│   ├── G.pt  K.pt  B.pt            # trained weights (about 6 MB each)
│   └── models_info.json
└── docs/
    └── images/                     # annotated results, plots
```

## Run the notebooks (Google Colab)

Open the notebooks in order. Notebooks 01 to 03 need a **GPU** runtime (`Runtime > Change runtime type > T4 GPU`).

| # | Notebook | What it does |
|---|---|---|
| 1 | `01_check_datasets` | Downloads the Roboflow datasets, lists classes and label types, shows annotated samples |
| 2 | `02_merge_datasets` | Remaps classes and builds the merged `G`, `K`, `B` datasets, writes `nadhir_merged.zip` |
| 3 | `03_train_eval` | Trains the three models, evaluates them on the test split, exports `G.pt`, `K.pt`, `B.pt` |
| 4 | `04_final_reader` | Writes `nadhir_reader.py`, tests it on test images and on your own photos |

Setup:

- Add your Roboflow API key as a Colab secret named `ROBOFLOW_KEY` (never write it in a notebook).
- Colab erases `/content` when the runtime restarts. Save `nadhir_merged.zip` and the models to Google Drive (or download them) before changing the runtime type.
- Paths to Google Drive are set at the top of each notebook; change them there.
- `QUICK_TEST = True` in notebook 03 runs a very short training to check the whole pipeline.

## Use the reader

```bash
pip install -r requirements.txt
export NADHIR_MODELS=models            # folder containing G.pt, K.pt, B.pt
python src/nadhir_reader.py photo.jpg
```

```python
import os; os.environ['NADHIR_MODELS'] = 'models'
import nadhir_reader as nr

nr.DIALS = [{'dial_id': 'oil_temp', 'vmin': 0, 'vmax': 120, 'unit': '°C', 'roi': None}]
nr.LAMPS = [{'lamp_id': 'alarm_red', 'roi': None}]

reading = nr.read_image('photo.jpg')       # dict in the dashboard format
reading = nr.read_sequence(five_images)    # smooths each dial with the median of 5 readings
```

### Calibration

- **One dial = one entry** in `nr.DIALS`: `dial_id`, `vmin`, `vmax`, `unit`, optional `roi` (`[x1, y1, x2, y2]` in pixels). Without a `roi`, dials are matched from left to right.
- `vmin` / `vmax` are the scale values **at the places where K puts the `min` and `max` points** (check the annotated image), not always the smallest and largest printed numbers. The scale must be linear.
- `clockwise=False` if a scale runs counter-clockwise.
- **Without calibration the reader returns `0 to 100`: the position of the needle as a percentage of the full scale, not a physical value.**
- Lamps: one entry per lamp in `nr.LAMPS` (`lamp_id`, optional `roi`).
- Useful constants in `nadhir_reader.py`: `DIAL_OK`, `DIAL_UNCERTAIN`, `LAMP_OK`, `LAMP_UNCERTAIN`, `END_TOL_DEG` (tolerance in degrees at both ends of the scale), `USE_HSV_CHECK`.

### Integration with the dashboard

The dashboard does not need Python or YOLO: it receives the JSON. A small script on the demo laptop loads `nadhir_reader`, reads an image every few seconds and sends the JSON to the dashboard API (route to be agreed with the dashboard team).

## Datasets

All datasets come from Roboflow Universe, exported in YOLOv8 format. **Check the licence of each one on its page before reusing or redistributing it.**

| Folder | Source (workspace / project, version) | Used for | Licence |
|---|---|---|---|
| `analog_gauge` | dataset-qxuat / analog-gauge-wj1r6, v2 | K (images are already tight crops) | to verify |
| `analog_meter` | hager-sayed-knqqb / analog-meter-dmoh4, v9 | K (re-cropped around the 4 points) | to verify |
| `gauge_analog` | dattb / gauge_analog, v2 | G (class `1` only) | to verify |
| `gauge_reading` | dylan-kramp-gauge-training / gauge-reading-ssxl1, v4 | G (class `GAUGE`) | to verify |
| `thermometer` | deep-learning-fhr1s / thermometer-ilojw, v1 | G | to verify |
| `voltmeter` | meter-upcim / voltmeter-5typs, v2 | G (capped at 800 images) | to verify |
| `led_detector` | dmitry-nasonov / led-detector-fsdy5, v4 | B | to verify |
| `led_on_off` | dmitry-nasonov / led-detector-on-off, v1 | B | to verify |

Checked and **excluded**: `electric_meter` (kWh digit counters, not needle dials) and `light_status` (office ceiling lamps, not indicator lamps).

Merged datasets (images per split):

| Set | Train | Valid | Test |
|---|---|---|---|
| G (gauge) | 1735 | 213 | 68 |
| K (4 points) | 5869 | 2317 | 967 |
| B (lamps) | 4445 | 61 | 60 |

Lit lamps of any colour are `lamp_on`, unlit lamps are `lamp_off`; there are no colour classes. The LED datasets have no test split, so half of their validation images were used as test.

## Training

YOLOv8n (`yolov8n.pt`), image size 640, batch 32, Colab T4 GPU, seed 0.

| Model | Epochs | Time | Notes |
|---|---|---|---|
| G | 50 | about 0.31 h | defaults |
| K | 30 | about 0.79 h | no horizontal flip (a mirrored dial does not exist) |
| B | 40 | about 0.63 h | brightness augmentation reduced (`hsv_v=0.2`) |

## Results (test split)

| Model | Precision | Recall | mAP50 | mAP50-95 |
|---|---|---|---|---|
| G | 0.999 | 1.000 | 0.995 | 0.991 |
| K | 0.819 | 0.781 | 0.799 | 0.441 |
| B | 0.963 | 0.972 | 0.988 | 0.827 |

K point positions on the 967 test images (error as % of the image side, mean / median):

| Point | Found | Error |
|---|---|---|
| center | 99.7 % | 0.52 / 0.19 |
| tip | 96.7 % | 1.63 / 0.53 |
| min | 98.4 % | 2.70 / 0.94 |
| max | 96.7 % | 2.43 / 0.74 |

Needle reading from the K labels' own geometry: all four points found in 88.2 % of images; error as % of the full scale: median 0.27 %, 90th percentile 0.96 %, mean 2.48 % (a few images with large errors raise the mean).

## Known limitations

- **B is trained on close-ups of 5 mm LEDs.** Its validation and test sets are very small (61 and 60 images), so its metrics are noisy. In an informal test on a few real photos, a lit warning beacon was reported as off. It needs real photos of indicator lamps, on and off.
- **K is trained mostly on front views.** Small dials, oblique views and dials in cluttered scenes can fall back to the less accurate OpenCV method.
- **G can miss a dial that fills the whole image** (tight crops).
- **The scale is not read from the dial.** `vmin` and `vmax` must be given for each dial; scales must be linear. Dials with two scales need a check of which one K uses.
- No lamp colour, no siren, no system state in this module's output.

## Next steps

- Read the scale (`vmin`, `vmax`, unit) automatically from the numbers printed on the dial.
- Add real photos of indicator lamps and dials taken in conditions close to the substation, and retrain B and K.
- Evaluate end to end on images with known ground-truth readings and tune the confidence thresholds from the measured errors.
- Connect the reader to the simulator and to the dashboard.

## Credits

Datasets: the Roboflow Universe projects listed above (authors and licences on their pages). Models: [Ultralytics YOLOv8](https://github.com/ultralytics/ultralytics). Test photos used during development are not redistributed in this repository.

Licence of this code: to be decided by the team.
