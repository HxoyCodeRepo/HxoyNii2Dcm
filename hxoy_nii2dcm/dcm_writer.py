"""
DICOM series and slice writer for HxoyNii2Dcm.
"""

from __future__ import annotations

import copy
import logging
import os
from typing import Any, Dict

import numpy as np
import pydicom as pyd

from hxoy_nii2dcm.utils import format_ds, save_dicom

logger = logging.getLogger(__name__)


def write_slice(dcm: Any, img_data: np.ndarray, slice_index: int, output_dir: Any) -> str:
    """
    Write a single 2D DICOM slice from a 3D scaled integer array.

    :param dcm: HxoyNii2Dcm Dicom object
    :param img_data: [nX, nY, nZ] integer pixel array (dtype '<u2' or '<i2')
    :param slice_index: 0-based slice index along axis 2
    :param output_dir: directory to write IM_XXXX.dcm into
    :return: full path to the written DICOM file
    """
    n_slices = img_data.shape[2]
    width = max(4, len(str(n_slices)))
    output_filename = f"IM_{slice_index + 1:0{width}d}.dcm"
    output_path = os.path.join(str(output_dir), output_filename)

    # Transpose (nX, nY) -> (Rows=nY, Columns=nX) to match ITK/SimpleITK/DICOM layout
    expected_dtype = (
        np.dtype("<i2") if int(dcm.ds.PixelRepresentation) == 1 else np.dtype("<u2")
    )
    img_slice = np.ascontiguousarray(img_data[:, :, slice_index].T, dtype=expected_dtype)

    # Per-slice stored pixel extrema (DICOM PS3.3 C.7.6.3.1.1) with explicit US/SS VR
    extrema_vr = "SS" if int(dcm.ds.PixelRepresentation) == 1 else "US"
    dcm.ds.add_new((0x0028, 0x0106), extrema_vr, int(img_slice.min()))
    dcm.ds.add_new((0x0028, 0x0107), extrema_vr, int(img_slice.max()))

    # Unique SOPInstanceUID synced to File Meta MediaStorageSOPInstanceUID
    sop_uid = pyd.uid.generate_uid()
    dcm.ds.SOPInstanceUID = sop_uid
    dcm.ds.file_meta.MediaStorageSOPInstanceUID = sop_uid

    # Write little-endian pixel bytes
    dcm.ds.PixelData = img_slice.tobytes()

    save_dicom(dcm.ds, output_path)
    return output_path


def transfer_nii_hdr_series_tags(dcm: Any, nii2dcm_parameters: Dict[str, Any]) -> None:
    """
    Transfer NIfTI-derived Series-level parameters to an HxoyNii2Dcm Dicom object.
    """
    dcm.ds.Rows = int(nii2dcm_parameters["Rows"])
    dcm.ds.Columns = int(nii2dcm_parameters["Columns"])
    dcm.ds.PixelSpacing = [
        format_ds(float(v)) for v in nii2dcm_parameters["PixelSpacing"]
    ]
    dcm.ds.SliceThickness = format_ds(float(nii2dcm_parameters["SliceThickness"]))
    dcm.ds.SpacingBetweenSlices = format_ds(
        float(nii2dcm_parameters["SpacingBetweenSlices"])
    )
    dcm.ds.ImageOrientationPatient = [
        format_ds(float(v)) for v in nii2dcm_parameters["ImageOrientationPatient"]
    ]

    # Bit depth & pixel representation matching the scaled pixel array
    if "BitsAllocated" in nii2dcm_parameters:
        dcm.ds.BitsAllocated = int(nii2dcm_parameters["BitsAllocated"])
    if "BitsStored" in nii2dcm_parameters:
        dcm.ds.BitsStored = int(nii2dcm_parameters["BitsStored"])
    if "HighBit" in nii2dcm_parameters:
        dcm.ds.HighBit = int(nii2dcm_parameters["HighBit"])
    if "PixelRepresentation" in nii2dcm_parameters:
        dcm.ds.PixelRepresentation = int(nii2dcm_parameters["PixelRepresentation"])

    # AcquisitionMatrix belongs to MR Image Module only
    if dcm.ds.get("Modality", "") == "MR":
        dcm.ds.AcquisitionMatrix = [
            int(v) for v in nii2dcm_parameters["AcquisitionMatrix"]
        ]

    # CT ImageType 3rd value: AXIAL vs OTHER based on physical plane normal
    if dcm.ds.get("Modality", "") == "CT" and "IsAxial" in nii2dcm_parameters:
        plane_label = "AXIAL" if nii2dcm_parameters["IsAxial"] else "OTHER"
        dcm.ds.ImageType = ["DERIVED", "SECONDARY", plane_label]

    dcm.ds.WindowCenter = format_ds(float(nii2dcm_parameters["WindowCenter"]))
    dcm.ds.WindowWidth = format_ds(float(nii2dcm_parameters["WindowWidth"]))
    if nii2dcm_parameters.get("VOILUTFunction"):
        dcm.ds.VOILUTFunction = nii2dcm_parameters["VOILUTFunction"]

    dcm.ds.RescaleIntercept = format_ds(float(nii2dcm_parameters["RescaleIntercept"]))
    dcm.ds.RescaleSlope = format_ds(float(nii2dcm_parameters["RescaleSlope"]))


def transfer_nii_hdr_instance_tags(
    dcm: Any, nii2dcm_parameters: Dict[str, Any], instance_index: int
) -> None:
    """
    Transfer NIfTI-derived Instance-level parameters for a single slice.
    """
    dcm.ds.InstanceNumber = int(nii2dcm_parameters["InstanceNumber"][instance_index])
    dcm.ds.SliceLocation = format_ds(
        float(nii2dcm_parameters["SliceLocation"][instance_index])
    )
    ipp = nii2dcm_parameters["ImagePositionPatient"][instance_index]
    dcm.ds.ImagePositionPatient = [
        format_ds(float(ipp[0])),
        format_ds(float(ipp[1])),
        format_ds(float(ipp[2])),
    ]


def transfer_ref_dicom_series_tags(
    dcm: Any,
    ref_dcm: pyd.Dataset,
    preserve_frame_of_reference: bool = False,
) -> None:
    """
    Transfer Series/Study/Patient/Equipment attributes from a reference DICOM into dcm.

    Always keeps UTF-8 ('ISO_IR 192') as SpecificCharacterSet so non-ASCII text
    (e.g. Chinese GB18030 / UTF-8 patient and institution names) encodes losslessly
    without UnicodeEncodeError.
    """
    attrs = list(getattr(dcm, "attributes_to_transfer", []))
    if preserve_frame_of_reference and "FrameOfReferenceUID" not in attrs:
        attrs.append("FrameOfReferenceUID")

    # Ensure UTF-8 encoding before writing decoded Unicode strings from ref_dcm
    dcm.ds.SpecificCharacterSet = "ISO_IR 192"

    for attr in attrs:
        if attr not in ref_dcm:
            continue
        try:
            elem = ref_dcm[attr]
            value = copy.deepcopy(elem.value)
            setattr(dcm.ds, attr, value)
        except Exception as exc:
            logger.warning(
                "Could not transfer attribute '%s' from reference DICOM: %s",
                attr,
                exc,
            )
