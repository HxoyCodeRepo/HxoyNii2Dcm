"""
Utility functions for HxoyNii2Dcm:
- DICOM DS (Decimal String) formatting within the 16-character VR limit
- Window/level presets and argument parsing (including CT clinical presets)
- Dual pydicom 2.x / 3.x compatible DICOM saving
"""

from __future__ import annotations

import inspect
import logging
import math
import os
from typing import Dict, Optional, Tuple, Union

import pydicom as pyd
from pydicom.dataset import Dataset, FileMetaDataset

logger = logging.getLogger(__name__)

# Clinical CT Window/Level presets: (WindowCenter, WindowWidth) in HU
WINDOW_PRESETS: Dict[str, Tuple[float, float]] = {
    "soft_tissue": (40.0, 400.0),
    "abdomen": (50.0, 350.0),
    "mediastinum": (50.0, 350.0),
    "lung": (-600.0, 1500.0),
    "bone": (400.0, 1800.0),
    "brain": (40.0, 80.0),
    "stroke": (32.0, 8.0),
    "liver": (60.0, 150.0),
    "angio": (300.0, 600.0),
}

_SAVE_AS_HAS_ENFORCE_FILE_FORMAT = (
    "enforce_file_format" in inspect.signature(Dataset.save_as).parameters
)


def format_ds(value: float) -> str:
    """
    Format a numeric value as a valid DICOM DS (Decimal String) guaranteed to be
    <= 16 characters while retaining maximum floating-point precision.
    """
    val = float(value)
    if not math.isfinite(val):
        raise ValueError(f"Cannot format non-finite value {value!r} as DICOM DS.")

    # Snap numerical noise near zero and eliminate '-0'
    if abs(val) < 1e-12:
        return "0"

    # Format exact integers without trailing '.0' when within exact float/int range
    if val.is_integer() and abs(val) < 1e15:
        int_str = str(int(val))
        if len(int_str) <= 16:
            return int_str

    for sig_digits in (10, 9, 8, 7, 6):
        formatted = f"{val:.{sig_digits}g}"
        if formatted == "-0":
            return "0"
        if len(formatted) <= 16:
            return formatted

    raise ValueError(f"Unable to format {value!r} within DICOM 16-char DS limit.")


def parse_window_arg(
    window: Optional[Union[str, Tuple[float, float]]]
) -> Optional[Tuple[float, float]]:
    """
    Parse a window specification into (WindowCenter, WindowWidth) or None for auto.

    Accepts:
    - None or 'auto' -> None
    - Named preset from WINDOW_PRESETS (e.g. 'lung', 'soft-tissue', 'bone')
    - Pair string 'WC,WW' or 'WC/WW' (e.g. '40,400', '-600/1500')
    - 2-tuple/list of numbers (wc, ww)
    """
    if window is None:
        return None

    if isinstance(window, str):
        cleaned = window.strip().lower()
        if cleaned in ("", "auto"):
            return None

        preset_key = cleaned.replace("-", "_").replace(" ", "_")
        if preset_key in WINDOW_PRESETS:
            return WINDOW_PRESETS[preset_key]

        sep = "," if "," in cleaned else ("/" if "/" in cleaned else None)
        if sep is None:
            valid_presets = ", ".join(sorted(WINDOW_PRESETS.keys()))
            raise ValueError(
                f"Invalid window specification '{window}'. "
                f"Use 'WC,WW' (e.g. '40,400'), 'auto', or a preset: {valid_presets}."
            )
        parts = [p.strip() for p in cleaned.split(sep)]
        if len(parts) != 2:
            raise ValueError(
                f"Invalid window specification '{window}'. Expected 'WC,WW'."
            )
        wc, ww = float(parts[0]), float(parts[1])
    elif isinstance(window, (tuple, list)) and len(window) == 2:
        wc, ww = float(window[0]), float(window[1])
    else:
        raise ValueError(f"Invalid window specification: {window!r}")

    if not (math.isfinite(wc) and math.isfinite(ww)):
        raise ValueError(f"Window values must be finite, got ({wc}, {ww}).")
    if ww <= 0:
        raise ValueError(f"WindowWidth must be > 0, got {ww}.")

    return (wc, ww)


def save_dicom(ds: Dataset, filepath: Union[str, os.PathLike]) -> None:
    """
    Save a pydicom Dataset with compliant File Meta Information, compatible with
    both pydicom 2.x and pydicom 3.x.
    """
    if not hasattr(ds, "file_meta") or ds.file_meta is None:
        ds.file_meta = FileMetaDataset()

    if not ds.file_meta.get("FileMetaInformationVersion"):
        ds.file_meta.FileMetaInformationVersion = b"\x00\x01"
    if not ds.file_meta.get("TransferSyntaxUID"):
        ds.file_meta.TransferSyntaxUID = pyd.uid.ExplicitVRLittleEndian
    if not ds.file_meta.get("ImplementationClassUID"):
        ds.file_meta.ImplementationClassUID = pyd.uid.PYDICOM_IMPLEMENTATION_UID
    if not ds.file_meta.get("ImplementationVersionName"):
        ds.file_meta.ImplementationVersionName = "HxoyNii2Dcm"

    sop_class = ds.get("SOPClassUID", "")
    if sop_class:
        ds.file_meta.MediaStorageSOPClassUID = sop_class

    sop_instance = ds.get("SOPInstanceUID", "")
    if sop_instance:
        ds.file_meta.MediaStorageSOPInstanceUID = sop_instance

    if _SAVE_AS_HAS_ENFORCE_FILE_FORMAT:
        ds.save_as(str(filepath), enforce_file_format=True)
    else:
        ds.is_little_endian = True
        ds.is_implicit_VR = False
        ds.save_as(str(filepath), write_like_original=False)
