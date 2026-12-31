"""
NIfTI volume loading, RAS+ -> LPS+ geometry extraction, and lossless/high-precision
pixel intensity scaling for DICOM conversion.
"""

from __future__ import annotations

from dataclasses import dataclass
import logging
import math
from typing import Any, Dict, Optional, Tuple

import numpy as np

from hxoy_nii2dcm.utils import format_ds

logger = logging.getLogger(__name__)

# Diagonal transformation from NIfTI world coordinates (RAS+) to DICOM Patient (LPS+)
_RAS_TO_LPS = np.array([-1.0, -1.0, 1.0], dtype=np.float64)


@dataclass
class ScaledPixelData:
    """Scaled integer pixel array together with DICOM Modality LUT metadata."""

    pixel_array: np.ndarray  # shape (nX, nY, nZ), dtype '<u2' or '<i2'
    rescale_intercept: float
    rescale_slope: float
    bits_allocated: int
    bits_stored: int
    high_bit: int
    pixel_representation: int  # 0 = unsigned (uint16), 1 = signed (int16)
    min_real: float
    max_real: float


class Nifti:
    """Utility methods for extracting pixel data and geometry from nibabel NIfTI images."""

    @staticmethod
    def load_3d_array(nib_nii: Any, dicom_type: Optional[str] = None) -> np.ndarray:
        """
        Load a 3D NIfTI volume (or 4D with trailing singleton dimension) as a fresh
        floating-point array without mutating nibabel's internal cache, and sanitize
        any NaN/Inf voxels.
        """
        data_dtype = (
            np.float64
            if getattr(nib_nii.dataobj, "dtype", None) == np.float64
            else np.float32
        )
        raw = np.array(
            nib_nii.get_fdata(caching="unchanged", dtype=data_dtype),
            dtype=data_dtype,
            copy=True,
        )

        if raw.ndim == 3:
            data = raw
        elif raw.ndim == 4 and raw.shape[3] == 1:
            data = raw[:, :, :, 0]
        else:
            raise ValueError(
                f"Expected a 3D NIfTI volume (or 4D with trailing singleton), "
                f"got {raw.ndim}D array with shape {raw.shape}."
            )

        if any(dim < 1 for dim in data.shape):
            raise ValueError(f"Invalid NIfTI volume dimensions: {data.shape}.")

        non_finite = ~np.isfinite(data)
        if np.any(non_finite):
            finite_vals = data[~non_finite]
            if finite_vals.size == 0:
                raise ValueError("NIfTI volume contains no finite voxel values.")
            min_f = float(np.min(finite_vals))
            max_f = float(np.max(finite_vals))
            nan_fill = (
                -1024.0
                if (dicom_type and dicom_type.upper() == "CT" and min_f <= 0.0)
                else (0.0 if min_f >= 0.0 else min_f)
            )
            logger.warning(
                "Sanitizing %d non-finite voxel(s) (NaN -> %s, Inf -> [%s, %s]).",
                int(np.sum(non_finite)),
                nan_fill,
                min_f,
                max_f,
            )
            data = np.nan_to_num(data, nan=nan_fill, posinf=max_f, neginf=min_f)

        return data

    @staticmethod
    def _is_integer_like(data: np.ndarray, nib_nii: Any = None) -> bool:
        """Check whether voxel values are effectively integers without large allocations."""
        if nib_nii is not None:
            raw_dtype = getattr(nib_nii.dataobj, "dtype", None)
            hdr = getattr(nib_nii, "header", None)
            if raw_dtype is not None and np.issubdtype(raw_dtype, np.integer):
                slope = float(hdr["scl_slope"]) if hdr is not None else 1.0
                inter = float(hdr["scl_inter"]) if hdr is not None else 0.0
                if (
                    math.isnan(slope)
                    or slope in (0.0, 1.0)
                ) and (math.isnan(inter) or float(inter).is_integer()):
                    return True

        # Slice-by-slice check to keep peak memory small on large CT volumes
        for k in range(data.shape[2]):
            sl = data[:, :, k]
            if np.any(np.abs(sl - np.rint(sl)) > 1e-4):
                return False
        return True

    @staticmethod
    def scale_pixel_data(
        data: np.ndarray,
        dicom_type: Optional[str] = None,
        signed: bool = False,
        nib_nii: Any = None,
    ) -> ScaledPixelData:
        """
        Convert floating-point NIfTI volume into 16-bit DICOM stored pixel values
        with exact or high-precision RescaleSlope / RescaleIntercept.

        - CT (default unsigned): preserves negative HU via RescaleIntercept (-1024 for
          standard CT, or floor(min) for extended range) and RescaleSlope = 1.0.
        - CT (signed=True): stores int16 directly with PixelRepresentation=1.
        - MR / Generic: lossless uint16 for integer ranges <= 65535 (with intercept
          offset if negative); full 16-bit linear scaling for float or wide-range data.
        - SVR: clamps negative SVRTK background to 0 on a copy before scaling.
        """
        dtype_upper = dicom_type.upper() if dicom_type else None
        work = np.where(data < 0.0, 0.0, data) if dtype_upper == "SVR" else data

        min_val = float(np.min(work))
        max_val = float(np.max(work))
        span = max_val - min_val
        int_like = Nifti._is_integer_like(work, nib_nii=nib_nii)

        if signed:
            pixel_rep = 1
            out_dtype = np.dtype("<i2")
            if span == 0.0:
                if int_like and -32768.0 <= min_val <= 32767.0:
                    intercept, slope = 0.0, 1.0
                    stored = np.full(work.shape, int(round(min_val)), dtype=out_dtype)
                else:
                    intercept, slope = min_val, 1.0
                    stored = np.zeros(work.shape, dtype=out_dtype)
            elif (
                (dtype_upper == "CT" and (int_like or span >= 10.0)) or int_like
            ) and -32768.0 <= min_val and max_val <= 32767.0:
                intercept, slope = 0.0, 1.0
                stored = np.clip(np.rint(work), -32768, 32767).astype(out_dtype)
            elif int_like and span <= 65535.0:
                intercept = float(math.floor(min_val) + 32768)
                slope = 1.0
                stored = np.clip(np.rint(work - intercept), -32768, 32767).astype(
                    out_dtype
                )
            else:
                slope = span / 65535.0
                intercept = min_val + 32768.0 * slope
                stored = np.clip(
                    np.rint((work - intercept) / slope), -32768, 32767
                ).astype(out_dtype)
        else:
            pixel_rep = 0
            out_dtype = np.dtype("<u2")
            if span == 0.0:
                if dtype_upper == "CT" and int_like and -1024.0 <= min_val <= 64511.0:
                    intercept, slope = -1024.0, 1.0
                    stored = np.full(
                        work.shape, int(round(min_val + 1024.0)), dtype=out_dtype
                    )
                elif int_like and 0.0 <= min_val <= 65535.0:
                    intercept, slope = 0.0, 1.0
                    stored = np.full(work.shape, int(round(min_val)), dtype=out_dtype)
                else:
                    intercept, slope = min_val, 1.0
                    stored = np.zeros(work.shape, dtype=out_dtype)
            elif dtype_upper == "CT" and (int_like or span >= 10.0):
                if min_val >= -1024.0 and max_val <= 64511.0:
                    intercept, slope = -1024.0, 1.0
                    stored = np.clip(np.rint(work + 1024.0), 0, 65535).astype(out_dtype)
                elif span <= 65535.0:
                    intercept = float(math.floor(min_val))
                    slope = 1.0
                    stored = np.clip(np.rint(work - intercept), 0, 65535).astype(
                        out_dtype
                    )
                else:
                    intercept = min_val
                    slope = span / 65535.0
                    stored = np.clip(
                        np.rint((work - intercept) / slope), 0, 65535
                    ).astype(out_dtype)
            elif int_like and min_val >= 0.0 and max_val <= 65535.0:
                intercept, slope = 0.0, 1.0
                stored = np.clip(np.rint(work), 0, 65535).astype(out_dtype)
            elif int_like and span <= 65535.0:
                intercept = float(math.floor(min_val))
                slope = 1.0
                stored = np.clip(np.rint(work - intercept), 0, 65535).astype(out_dtype)
            else:
                intercept = min_val
                slope = span / 65535.0
                stored = np.clip(
                    np.rint((work - intercept) / slope), 0, 65535
                ).astype(out_dtype)

        # Real-world min/max reconstructed from stored pixel values
        min_real = float(stored.min()) * slope + intercept
        max_real = float(stored.max()) * slope + intercept

        return ScaledPixelData(
            pixel_array=stored,
            rescale_intercept=intercept,
            rescale_slope=slope,
            bits_allocated=16,
            bits_stored=16,
            high_bit=15,
            pixel_representation=pixel_rep,
            min_real=min_real,
            max_real=max_real,
        )

    @staticmethod
    def compute_window(
        min_real: float,
        max_real: float,
        dicom_type: Optional[str] = None,
        window_override: Optional[Tuple[float, float]] = None,
    ) -> Tuple[float, float, Optional[str]]:
        """
        Compute (WindowCenter, WindowWidth, VOILUTFunction) in real rescaled units.

        - Explicit window_override takes precedence.
        - CT with HU-like range defaults to soft-tissue window (40, 400).
        - Otherwise computes true midpoint (max + min) / 2 and width (max - min),
          using VOILUTFunction='LINEAR_EXACT' when dynamic range < 1.0.
        """
        if window_override is not None:
            wc, ww = window_override
            voi_func = "LINEAR_EXACT" if ww < 1.0 else None
            return wc, ww, voi_func

        dtype_upper = dicom_type.upper() if dicom_type else None
        if dtype_upper == "CT" and min_real < -200.0 and max_real > 100.0:
            return 40.0, 400.0, None

        wc = (max_real + min_real) / 2.0
        span = max_real - min_real
        if span <= 0.0:
            return wc, 1.0, None
        if span < 1.0:
            return wc, max(span, 1e-6), "LINEAR_EXACT"
        return wc, max(span, 1.0), None

    @staticmethod
    def get_nii2dcm_parameters(
        nib_nii: Any,
        scaled_pixels: Optional[ScaledPixelData] = None,
        dicom_type: Optional[str] = None,
        window_override: Optional[Tuple[float, float]] = None,
    ) -> Dict[str, Any]:
        """
        Extract DICOM Series & Instance parameters from a nibabel NIfTI object.

        Slice pixel layout follows the standard ITK / SimpleITK / DICOM convention:
        - Each slice is written as img_data[:, :, k].T with shape (Rows=nY, Columns=nX).
        - DICOM pixel (row=r, col=c) corresponds to NIfTI voxel (i=c, j=r, k).
        - Coordinates and direction cosines are transformed from NIfTI RAS+ to DICOM LPS+
          via diag(-1, -1, +1).
        """
        if scaled_pixels is None:
            data = Nifti.load_3d_array(nib_nii, dicom_type=dicom_type)
            scaled_pixels = Nifti.scale_pixel_data(
                data, dicom_type=dicom_type, nib_nii=nib_nii
            )

        nX, nY, nZ = scaled_pixels.pixel_array.shape
        n_rows = int(nY)
        n_cols = int(nX)
        n_instances = int(nZ)

        # Extract spacing and direction cosines directly from the 4x4 NIfTI affine
        affine = np.asarray(nib_nii.affine, dtype=np.float64)
        if affine.shape != (4, 4) or not np.all(np.isfinite(affine)):
            raise ValueError(f"Invalid NIfTI affine matrix: shape={affine.shape}")

        spacing_col = float(np.linalg.norm(affine[:3, 0]))  # NIfTI axis 0 -> DICOM col
        spacing_row = float(np.linalg.norm(affine[:3, 1]))  # NIfTI axis 1 -> DICOM row
        spacing_slice = float(np.linalg.norm(affine[:3, 2]))  # NIfTI axis 2 -> slice

        if spacing_col <= 0.0 or spacing_row <= 0.0 or spacing_slice <= 0.0:
            raise ValueError(
                f"Degenerate NIfTI affine with non-positive voxel spacing: "
                f"({spacing_col}, {spacing_row}, {spacing_slice})."
            )

        # Direction cosines in DICOM LPS+:
        # - First 3 values (row direction): direction of increasing column index (NIfTI axis 0)
        # - Last 3 values (col direction): direction of increasing row index (NIfTI axis 1)
        row_cosines = (_RAS_TO_LPS * affine[:3, 0]) / spacing_col
        col_cosines = (_RAS_TO_LPS * affine[:3, 1]) / spacing_row

        ortho_dot = float(abs(np.dot(row_cosines, col_cosines)))
        if ortho_dot > 1e-3:
            logger.warning(
                "In-plane NIfTI affine axes are not orthogonal (|dot|=%.6f); "
                "DICOM ImageOrientationPatient assumes orthogonal row/col vectors.",
                ortho_dot,
            )

        slice_normal = np.cross(row_cosines, col_cosines)
        normal_norm = float(np.linalg.norm(slice_normal))
        if normal_norm > 0.0:
            slice_normal = slice_normal / normal_norm

        is_axial = bool(abs(slice_normal[2]) > 0.9)

        # Per-instance ImagePositionPatient (0-indexed k -> exact voxel (0, 0, k) in LPS+)
        # and SliceLocation (signed projection along slice normal)
        image_pos_patient_array = []
        slice_locations = []
        for k in range(n_instances):
            pos_ras = affine @ np.array([0.0, 0.0, float(k), 1.0], dtype=np.float64)
            pos_lps = _RAS_TO_LPS * pos_ras[:3]
            image_pos_patient_array.append(
                [float(pos_lps[0]), float(pos_lps[1]), float(pos_lps[2])]
            )
            slice_locations.append(float(np.dot(pos_lps, slice_normal)))

        # Windowing in real rescaled units
        wc, ww, voi_lut_func = Nifti.compute_window(
            scaled_pixels.min_real,
            scaled_pixels.max_real,
            dicom_type=dicom_type,
            window_override=window_override,
        )

        # FOV (X=col, Y=row, Z=slice)
        fov_x = n_cols * spacing_col
        fov_y = n_rows * spacing_row
        fov_z = n_instances * spacing_slice

        return {
            # Series parameters
            "dimX": spacing_col,
            "dimY": spacing_row,
            "dimZ": spacing_slice,
            "SliceThickness": format_ds(spacing_slice),
            "SpacingBetweenSlices": format_ds(spacing_slice),
            "AcquisitionMatrix": [0, n_rows, n_cols, 0],
            "Rows": n_rows,
            "Columns": n_cols,
            "NumberOfSlices": n_instances,
            "NumberOfInstances": n_instances,
            # DICOM PixelSpacing = [Row Spacing (between adjacent rows), Col Spacing (between adjacent cols)]
            "PixelSpacing": [format_ds(spacing_row), format_ds(spacing_col)],
            "FOV": [fov_x, fov_y, fov_z],
            "BitsAllocated": scaled_pixels.bits_allocated,
            "BitsStored": scaled_pixels.bits_stored,
            "HighBit": scaled_pixels.high_bit,
            "PixelRepresentation": scaled_pixels.pixel_representation,
            "SmallestImagePixelValue": int(scaled_pixels.pixel_array.min()),
            "LargestImagePixelValue": int(scaled_pixels.pixel_array.max()),
            "WindowCenter": format_ds(wc),
            "WindowWidth": format_ds(ww),
            "VOILUTFunction": voi_lut_func,
            "RescaleIntercept": format_ds(scaled_pixels.rescale_intercept),
            "RescaleSlope": format_ds(scaled_pixels.rescale_slope),
            "ImageOrientationPatient": [
                format_ds(row_cosines[0]),
                format_ds(row_cosines[1]),
                format_ds(row_cosines[2]),
                format_ds(col_cosines[0]),
                format_ds(col_cosines[1]),
                format_ds(col_cosines[2]),
            ],
            "IsAxial": is_axial,
            # Instance parameters
            "InstanceNumber": [k + 1 for k in range(n_instances)],
            "SliceLocation": [format_ds(loc) for loc in slice_locations],
            "ImagePositionPatient": [
                [format_ds(p[0]), format_ds(p[1]), format_ds(p[2])]
                for p in image_pos_patient_array
            ],
        }
