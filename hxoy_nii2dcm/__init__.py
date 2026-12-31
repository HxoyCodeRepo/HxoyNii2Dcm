"""
HxoyNii2Dcm: NIfTI (.nii / .nii.gz) to standards-compliant DICOM Series conversion.
"""

from hxoy_nii2dcm._version import __version__
from hxoy_nii2dcm.dcm import Dicom, DicomCT, DicomMRI
from hxoy_nii2dcm.nii import Nifti
from hxoy_nii2dcm.run import run_hxoy_nii2dcm, run_nii2dcm
from hxoy_nii2dcm.svr import DicomMRISVR

__all__ = [
    "__version__",
    "Dicom",
    "DicomCT",
    "DicomMRI",
    "DicomMRISVR",
    "Nifti",
    "run_hxoy_nii2dcm",
    "run_nii2dcm",
]
