"""
HxoyNii2Dcm runner: orchestrates NIfTI loading, geometry/intensity extraction,
DICOM object construction, optional reference metadata transfer, and slice writing.
"""

from __future__ import annotations

import logging
from os.path import abspath
from pathlib import Path
from typing import List, Optional, Tuple, Union

import nibabel as nib
import pydicom as pyd

import hxoy_nii2dcm.dcm
import hxoy_nii2dcm.nii
import hxoy_nii2dcm.svr
from hxoy_nii2dcm.dcm_writer import (
    transfer_nii_hdr_instance_tags,
    transfer_nii_hdr_series_tags,
    transfer_ref_dicom_series_tags,
    write_slice,
)
from hxoy_nii2dcm.utils import parse_window_arg

logger = logging.getLogger(__name__)

SUPPORTED_DICOM_TYPES = ("CT", "MR", "MRI", "SVR", "SC")


def _normalize_dicom_type(dicom_type: Optional[str]) -> Optional[str]:
    if dicom_type is None:
        return None
    normalized = dicom_type.strip().upper()
    if normalized == "":
        return None
    if normalized not in SUPPORTED_DICOM_TYPES:
        raise ValueError(
            f"Unsupported dicom_type '{dicom_type}'. "
            f"Supported types: {', '.join(SUPPORTED_DICOM_TYPES)}."
        )
    if normalized == "MRI":
        return "MR"
    if normalized == "SC":
        return None
    return normalized


def run_nii2dcm(
    input_nii_path: Union[str, Path],
    output_dcm_path: Union[str, Path],
    dicom_type: Optional[str] = None,
    ref_dicom_file: Optional[Union[str, Path]] = None,
    window: Optional[Union[str, Tuple[float, float]]] = None,
    signed: bool = False,
    preserve_frame_of_reference: bool = False,
) -> List[str]:
    """
    Execute NIfTI to single-frame DICOM Series conversion.

    :param input_nii_path: path to input .nii or .nii.gz file
    :param output_dcm_path: output directory for generated DICOM slices (auto-created if absent)
    :param dicom_type: target DICOM modality ('CT', 'MR', 'MRI', 'SVR', 'SC', or None)
    :param ref_dicom_file: optional reference .dcm file for Series/Study/Patient metadata transfer
    :param window: optional 'WC,WW' string, (wc, ww) tuple, 'auto', or clinical preset name
    :param signed: if True, write signed int16 pixels (PixelRepresentation=1) instead of uint16
    :param preserve_frame_of_reference: if True, also transfer FrameOfReferenceUID from ref_dicom
    :return: list of written DICOM file paths
    """
    norm_type = _normalize_dicom_type(dicom_type)
    window_override = parse_window_arg(window)

    in_path = Path(input_nii_path)
    if not in_path.is_file():
        raise FileNotFoundError(f"Input NIfTI file not found: '{in_path}'")

    out_dir = Path(output_dcm_path)
    if out_dir.exists() and not out_dir.is_dir():
        raise NotADirectoryError(f"Output path exists and is not a directory: '{out_dir}'")
    out_dir.mkdir(parents=True, exist_ok=True)

    ref_dicom = None
    if ref_dicom_file is not None:
        ref_path = Path(ref_dicom_file)
        if not ref_path.is_file():
            raise FileNotFoundError(f"Reference DICOM file not found: '{ref_path}'")
        ref_dicom = pyd.dcmread(str(ref_path))

    # Load NIfTI volume once and compute scaled pixel array + DICOM geometry
    nii = nib.load(str(in_path))
    data = hxoy_nii2dcm.nii.Nifti.load_3d_array(nii, dicom_type=norm_type)
    scaled = hxoy_nii2dcm.nii.Nifti.scale_pixel_data(
        data, dicom_type=norm_type, signed=signed, nib_nii=nii
    )
    nii2dcm_parameters = hxoy_nii2dcm.nii.Nifti.get_nii2dcm_parameters(
        nii,
        scaled_pixels=scaled,
        dicom_type=norm_type,
        window_override=window_override,
    )

    # Instantiate target DICOM IOD object
    if norm_type is None:
        dicom = hxoy_nii2dcm.dcm.Dicom("hxoy_nii2dcm_dicom.dcm")
    elif norm_type == "CT":
        dicom = hxoy_nii2dcm.dcm.DicomCT("hxoy_nii2dcm_ct.dcm", signed=signed)
    elif norm_type == "MR":
        dicom = hxoy_nii2dcm.dcm.DicomMRI("hxoy_nii2dcm_mri.dcm")
    elif norm_type == "SVR":
        dicom = hxoy_nii2dcm.svr.DicomMRISVR("hxoy_nii2dcm_mri_svr.dcm")
    else:
        raise ValueError(f"Unsupported dicom_type '{dicom_type}'.")

    # Transfer NIfTI Series tags first
    transfer_nii_hdr_series_tags(dicom, nii2dcm_parameters)

    # Transfer reference DICOM metadata after NIfTI series tags (non-geometric tags only)
    if ref_dicom is not None:
        transfer_ref_dicom_series_tags(
            dicom,
            ref_dicom,
            preserve_frame_of_reference=preserve_frame_of_reference,
        )

    logger.info(
        "Writing %d %s DICOM slices to %s ...",
        nii2dcm_parameters["NumberOfInstances"],
        dicom.ds.Modality,
        abspath(out_dir),
    )

    written_files: List[str] = []
    for instance_index in range(nii2dcm_parameters["NumberOfInstances"]):
        transfer_nii_hdr_instance_tags(dicom, nii2dcm_parameters, instance_index)
        path = write_slice(dicom, scaled.pixel_array, instance_index, out_dir)
        written_files.append(path)

    logger.info(
        "Completed writing %d DICOM files to: %s", len(written_files), abspath(out_dir)
    )
    return written_files


run_hxoy_nii2dcm = run_nii2dcm
