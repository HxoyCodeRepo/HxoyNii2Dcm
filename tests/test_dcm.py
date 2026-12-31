import datetime
import pydicom as pyd
from pydicom.dataset import FileDataset, FileMetaDataset

from hxoy_nii2dcm.dcm import (
    CT_IMAGE_STORAGE_UID,
    MR_IMAGE_STORAGE_UID,
    SC_IMAGE_STORAGE_UID,
    Dicom,
    DicomCT,
    DicomMRI,
)
from hxoy_nii2dcm.modules.patient import Patient
from hxoy_nii2dcm.svr import DicomMRISVR

MIN_UID_LENGTH = 10
MAX_UID_LENGTH = 64


class TestDicom:
    def setup_method(self):
        self.dicom = Dicom()

    def test_base_dicom_metadata(self):
        today = datetime.datetime.now().strftime("%Y%m%d")
        assert self.dicom.file_meta.TransferSyntaxUID == pyd.uid.ExplicitVRLittleEndian
        assert self.dicom.file_meta.ImplementationVersionName == "HxoyNii2Dcm"
        assert self.dicom.ds.ProtocolName == "HxoyNii2Dcm"
        assert self.dicom.file_meta.MediaStorageSOPClassUID == SC_IMAGE_STORAGE_UID
        assert self.dicom.ds.SOPClassUID == SC_IMAGE_STORAGE_UID
        assert self.dicom.ds.Modality == "OT"
        assert self.dicom.ds.SpecificCharacterSet == "ISO_IR 192"
        assert list(self.dicom.ds.ImageType) == ["DERIVED", "SECONDARY"]
        assert self.dicom.ds.SamplesPerPixel == 1
        assert self.dicom.ds.PhotometricInterpretation == "MONOCHROME2"
        assert self.dicom.ds.BitsAllocated == 16
        assert self.dicom.ds.BitsStored == 16
        assert self.dicom.ds.HighBit == 15
        assert self.dicom.ds.PixelRepresentation == 0
        assert self.dicom.ds.PositionReferenceIndicator == ""
        assert self.dicom.ds.StudyID == ""
        assert self.dicom.ds.AccessionNumber == ""
        assert self.dicom.ds.PatientID == ""
        assert self.dicom.ds.PatientName == ""
        assert self.dicom.ds.ContentDate == today
        assert self.dicom.ds.AcquisitionDate == today
        assert self.dicom.ds.SeriesDate == today
        assert self.dicom.ds.StudyDate == today

    def test_add_module(self):
        self.dicom.add_module(Patient())
        assert self.dicom.ds.PatientID == ""
        assert self.dicom.ds.PatientSex == ""

    def test_get_file_meta_and_dataset(self):
        assert isinstance(self.dicom.get_file_meta(), FileMetaDataset)
        assert isinstance(self.dicom.get_dataset(), FileDataset)

    def test_save_as_produces_readable_dicom(self, tmp_path):
        out_file = tmp_path / "standalone.dcm"
        self.dicom.save_as(str(out_file))
        assert out_file.is_file()
        loaded = pyd.dcmread(str(out_file))
        assert loaded.SOPClassUID == SC_IMAGE_STORAGE_UID
        assert loaded.file_meta.MediaStorageSOPInstanceUID == loaded.SOPInstanceUID

    def test_init_study_and_series_tags(self):
        old_study_uid = self.dicom.ds.StudyInstanceUID
        self.dicom.init_study_tags()
        assert isinstance(self.dicom.ds.StudyInstanceUID, str)
        assert "." in self.dicom.ds.StudyInstanceUID
        assert self.dicom.ds.StudyInstanceUID != old_study_uid
        assert MIN_UID_LENGTH < len(self.dicom.ds.StudyInstanceUID) <= MAX_UID_LENGTH

        old_series_uid = self.dicom.ds.SeriesInstanceUID
        self.dicom.init_series_tags()
        assert isinstance(self.dicom.ds.SeriesInstanceUID, str)
        assert "." in self.dicom.ds.SeriesInstanceUID
        assert self.dicom.ds.SeriesInstanceUID != old_series_uid
        assert MIN_UID_LENGTH < len(self.dicom.ds.SeriesInstanceUID) <= MAX_UID_LENGTH
        assert len(str(self.dicom.ds.SeriesNumber)) == 4

    def test_dicom_ct_defaults(self):
        ct = DicomCT()
        assert ct.ds.Modality == "CT"
        assert ct.ds.SOPClassUID == CT_IMAGE_STORAGE_UID
        assert ct.file_meta.MediaStorageSOPClassUID == CT_IMAGE_STORAGE_UID
        assert list(ct.ds.ImageType) == ["DERIVED", "SECONDARY", "AXIAL"]
        assert ct.ds.BitsAllocated == 16
        assert ct.ds.BitsStored == 16
        assert ct.ds.HighBit == 15
        assert ct.ds.PixelRepresentation == 0
        assert ct.ds.RescaleType == "HU"
        assert ct.ds.KVP == ""
        assert "KVP" in ct.attributes_to_transfer
        assert "ConvolutionKernel" in ct.attributes_to_transfer
        assert "FrameOfReferenceUID" not in ct.attributes_to_transfer

        ct_signed = DicomCT(signed=True)
        assert ct_signed.ds.PixelRepresentation == 1
        assert ct_signed.ds.RescaleIntercept == "0"

    def test_dicom_mri_and_svr_defaults(self):
        mri = DicomMRI()
        assert mri.ds.Modality == "MR"
        assert mri.ds.SOPClassUID == MR_IMAGE_STORAGE_UID
        assert list(mri.ds.ImageType) == ["DERIVED", "SECONDARY", "OTHER"]
        assert mri.ds.BitsAllocated == 16
        assert mri.ds.BitsStored == 16
        assert mri.ds.HighBit == 15
        assert mri.ds.ScanningSequence == "RM"
        assert mri.ds.SequenceVariant == "NONE"
        assert "StudyTime" in mri.attributes_to_transfer
        assert "Manufacturer" in mri.attributes_to_transfer
        assert "PatientPosition" in mri.attributes_to_transfer

        svr = DicomMRISVR()
        assert svr.ds.MRAcquisitionType == "3D"
        assert "PatientPosition" not in svr.attributes_to_transfer
        # Ensure SVR did not mutate DicomMRI's transfer list
        assert "PatientPosition" in mri.attributes_to_transfer
