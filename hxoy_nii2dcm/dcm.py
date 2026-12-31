"""
Classes for creating standards-compliant DICOM objects from scratch:
- Dicom (Secondary Capture generic fallback)
- DicomCT (CT Image Storage with HU Modality LUT & CT Image Module)
- DicomMRI (MR Image Storage with MR Image Module)
"""

from __future__ import annotations

import datetime
import logging
import os
from random import randint
from typing import List, Optional

import pydicom as pyd
from pydicom.dataset import FileDataset, FileMetaDataset

from hxoy_nii2dcm.modules.common_instance_reference import CommonInstanceReference
from hxoy_nii2dcm.modules.ct_image import CTImage
from hxoy_nii2dcm.modules.frame_of_reference import FrameOfReference
from hxoy_nii2dcm.modules.general_acquisition import GeneralAcquisition
from hxoy_nii2dcm.modules.general_equipment import GeneralEquipment
from hxoy_nii2dcm.modules.general_image import GeneralImage
from hxoy_nii2dcm.modules.general_reference import GeneralReference
from hxoy_nii2dcm.modules.general_series import GeneralSeries
from hxoy_nii2dcm.modules.general_study import GeneralStudy
from hxoy_nii2dcm.modules.image_pixel import ImagePixel
from hxoy_nii2dcm.modules.image_plane import ImagePlane
from hxoy_nii2dcm.modules.mr_image import MRImage
from hxoy_nii2dcm.modules.patient import Patient
from hxoy_nii2dcm.modules.patient_study import PatientStudy
from hxoy_nii2dcm.modules.sop_common import SOPCommon
from hxoy_nii2dcm.modules.voi_lut import VOILUT
from hxoy_nii2dcm.utils import save_dicom

logger = logging.getLogger(__name__)

default_temp_filename = "hxoy_nii2dcm_tempfile.dcm"
nii2dcm_temp_filename = default_temp_filename

# Standard SOP Class UIDs
SC_IMAGE_STORAGE_UID = "1.2.840.10008.5.1.4.1.1.7"
CT_IMAGE_STORAGE_UID = "1.2.840.10008.5.1.4.1.1.2"
MR_IMAGE_STORAGE_UID = "1.2.840.10008.5.1.4.1.1.4"

# Common non-geometric clinical metadata safe to transfer from a reference DICOM
BASE_ATTRIBUTES_TO_TRANSFER: List[str] = [
    # Study & Series timestamps (paired Date + Time to avoid Frankenstein timestamps)
    "StudyDate",
    "StudyTime",
    "SeriesDate",
    "SeriesTime",
    "AcquisitionDate",
    "AcquisitionTime",
    # Study & Accession
    "StudyInstanceUID",
    "StudyID",
    "AccessionNumber",
    "StudyDescription",
    "ReferringPhysicianName",
    "PerformingPhysicianName",
    "OperatorsName",
    "RequestingPhysician",
    "RequestingService",
    "ProcedureCodeSequence",
    "ReferencedStudySequence",
    "RequestAttributesSequence",
    # Series & Equipment
    "SeriesDescription",
    "ProtocolName",
    "BodyPartExamined",
    "PatientPosition",
    "Manufacturer",
    "InstitutionName",
    "InstitutionAddress",
    "InstitutionalDepartmentName",
    "StationName",
    "ManufacturerModelName",
    "DeviceSerialNumber",
    "SoftwareVersions",
    # Patient
    "PatientName",
    "PatientID",
    "PatientBirthDate",
    "PatientSex",
    "PatientAge",
    "PatientSize",
    "PatientWeight",
]


class Dicom:
    """
    Base DICOM object using Secondary Capture Image Storage so even generic
    conversions without --dicom-type produce valid, readable DICOM files.
    """

    def __init__(self, filename: str = nii2dcm_temp_filename):
        self.filename = filename

        # Compliant File Meta Dataset (pydicom 2.x & 3.x compatible)
        self.file_meta = FileMetaDataset()
        self.file_meta.FileMetaInformationVersion = b"\x00\x01"
        self.file_meta.TransferSyntaxUID = pyd.uid.ExplicitVRLittleEndian
        self.file_meta.ImplementationClassUID = pyd.uid.PYDICOM_IMPLEMENTATION_UID
        self.file_meta.ImplementationVersionName = "HxoyNii2Dcm"
        self.file_meta.MediaStorageSOPClassUID = SC_IMAGE_STORAGE_UID

        # Dataset
        self.ds = FileDataset(
            filename, {}, file_meta=self.file_meta, preamble=b"\0" * 128
        )

        # Populate composite IOD modules first
        self.add_base_modules()

        # Generic Secondary Capture identifiers (overridden by CT/MR subclasses)
        self.ds.Modality = "OT"
        self.ds.SOPClassUID = SC_IMAGE_STORAGE_UID
        self.ds.ImageType = ["DERIVED", "SECONDARY"]

        # Consistent creation timestamps across Study/Series/Acquisition/Instance
        dt = datetime.datetime.now()
        date_str = dt.strftime("%Y%m%d")
        time_str = dt.strftime("%H%M%S.%f")

        self.ds.ContentDate = date_str
        self.ds.ContentTime = time_str
        self.ds.StudyDate = date_str
        self.ds.StudyTime = time_str
        self.ds.SeriesDate = date_str
        self.ds.SeriesTime = time_str
        self.ds.AcquisitionDate = date_str
        self.ds.AcquisitionTime = time_str
        self.ds.InstanceCreationDate = date_str
        self.ds.InstanceCreationTime = time_str

        # Default geometry & display attributes (overwritten from NIfTI metadata)
        self.ds.ImageOrientationPatient = ["1", "0", "0", "0", "1", "0"]
        self.ds.ImagePositionPatient = ["0", "0", "0"]
        self.ds.RescaleIntercept = "0"
        self.ds.RescaleSlope = "1"
        self.ds.WindowCenter = ""
        self.ds.WindowWidth = ""

        self.init_study_tags()
        self.init_series_tags()

        # Assign an initial valid SOPInstanceUID so standalone save_as() is compliant
        initial_sop_uid = pyd.uid.generate_uid()
        self.ds.SOPInstanceUID = initial_sop_uid
        self.file_meta.MediaStorageSOPInstanceUID = initial_sop_uid

        self.attributes_to_transfer: List[str] = list(BASE_ATTRIBUTES_TO_TRANSFER)

    def add_module(self, module_obj) -> None:
        """Merge DICOM elements from a Module into this dataset."""
        for elem in module_obj.ds:
            self.ds.add(elem)

    def add_base_modules(self) -> None:
        """Attach shared Patient, Study, Series, Equipment, Image, and SOP modules."""
        self.add_module(Patient())
        self.add_module(GeneralStudy())
        self.add_module(PatientStudy())
        self.add_module(GeneralSeries())
        self.add_module(FrameOfReference())
        self.add_module(GeneralEquipment())
        self.add_module(GeneralImage())
        self.add_module(GeneralAcquisition())
        self.add_module(GeneralReference())
        self.add_module(ImagePlane())
        self.add_module(ImagePixel())
        self.add_module(SOPCommon())
        self.add_module(CommonInstanceReference())
        self.add_module(VOILUT())

    def get_file_meta(self) -> FileMetaDataset:
        return self.file_meta

    def get_dataset(self) -> FileDataset:
        return self.ds

    def save_as(self, filename: Optional[str] = None) -> None:
        target = filename or self.filename
        logger.info("Writing DICOM to %s", os.path.abspath(target))
        save_dicom(self.ds, target)

    def init_study_tags(self) -> None:
        """Generate Study-level UIDs shared across all Series/Instances."""
        self.ds.StudyInstanceUID = pyd.uid.generate_uid()

    def init_series_tags(self) -> None:
        """Generate Series-level UIDs shared across all Instances in this Series."""
        self.ds.SeriesInstanceUID = pyd.uid.generate_uid()
        self.ds.FrameOfReferenceUID = pyd.uid.generate_uid()
        self.ds.SeriesNumber = str(randint(1000, 9999))
        self.ds.AcquisitionNumber = ""


class DicomCT(Dicom):
    """
    CT Image Storage DICOM object (SOP Class 1.2.840.10008.5.1.4.1.1.2) with full
    Hounsfield Unit (HU) Modality LUT support and CT Image Module attributes.
    """

    def __init__(self, filename: str = nii2dcm_temp_filename, signed: bool = False):
        super().__init__(filename)

        self.ds.Modality = "CT"
        self.file_meta.MediaStorageSOPClassUID = CT_IMAGE_STORAGE_UID
        self.ds.SOPClassUID = CT_IMAGE_STORAGE_UID

        self.add_module(CTImage(signed=signed))

        self.attributes_to_transfer = list(BASE_ATTRIBUTES_TO_TRANSFER) + [
            "KVP",
            "DataCollectionDiameter",
            "ReconstructionDiameter",
            "DistanceSourceToDetector",
            "DistanceSourceToPatient",
            "GantryDetectorTilt",
            "TableHeight",
            "RotationDirection",
            "ExposureTime",
            "XRayTubeCurrent",
            "Exposure",
            "FilterType",
            "GeneratorPower",
            "FocalSpots",
            "ConvolutionKernel",
            "SingleCollimationWidth",
            "TotalCollimationWidth",
            "TableSpeed",
            "TableFeedPerRotation",
            "SpiralPitchFactor",
            "CTDIvol",
            "ContrastBolusAgent",
            "AcquisitionNumber",
        ]


class DicomMRI(Dicom):
    """
    MR Image Storage DICOM object (SOP Class 1.2.840.10008.5.1.4.1.1.4) with
    full 16-bit dynamic range and compliant MR Image Module attributes.
    """

    def __init__(self, filename: str = nii2dcm_temp_filename):
        super().__init__(filename)

        self.ds.Modality = "MR"
        self.file_meta.MediaStorageSOPClassUID = MR_IMAGE_STORAGE_UID
        self.ds.SOPClassUID = MR_IMAGE_STORAGE_UID

        self.add_module(MRImage())

        self.attributes_to_transfer = list(BASE_ATTRIBUTES_TO_TRANSFER) + [
            "ScanningSequence",
            "SequenceVariant",
            "ScanOptions",
            "MRAcquisitionType",
            "SequenceName",
            "AngioFlag",
            "RepetitionTime",
            "EchoTime",
            "InversionTime",
            "NumberOfAverages",
            "ImagingFrequency",
            "ImagedNucleus",
            "MagneticFieldStrength",
            "NumberOfPhaseEncodingSteps",
            "EchoTrainLength",
            "PercentSampling",
            "PercentPhaseFieldOfView",
            "PixelBandwidth",
            "BeatRejectionFlag",
            "CardiacNumberOfImages",
            "ReceiveCoilName",
            "TransmitCoilName",
            "InPlanePhaseEncodingDirection",
            "FlipAngle",
            "SAR",
            "AcquisitionNumber",
            "RelatedSeriesSequence",
            "ConversionSourceAttributesSequence",
        ]
