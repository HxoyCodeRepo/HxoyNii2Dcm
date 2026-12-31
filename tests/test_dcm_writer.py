from pathlib import Path

import nibabel as nib
import numpy as np
import pydicom as pyd
import pytest

from hxoy_nii2dcm import dcm_writer
from hxoy_nii2dcm.dcm import Dicom, DicomCT, DicomMRI
from hxoy_nii2dcm.nii import Nifti
from hxoy_nii2dcm.utils import save_dicom

NII_FILE_PATH = (
    Path(__file__).resolve().parent
    / "data"
    / "DicomMRISVR"
    / "t2-svr-atlas-35wk.nii.gz"
)


def _create_chinese_ref_dicom(path, modality="CT", charset="GB18030"):
    ref = DicomCT() if modality == "CT" else DicomMRI()
    ref.ds.SpecificCharacterSet = charset
    ref.ds.PatientName = "张三^测试"
    ref.ds.PatientID = "P20260001"
    ref.ds.InstitutionName = "北京协和医院"
    ref.ds.StudyDescription = "胸部CT平扫薄层重建"
    ref.ds.SeriesDescription = "肺窗薄层1mm"
    ref.ds.Manufacturer = "GE MEDICAL SYSTEMS"
    ref.ds.StudyDate = "20240501"
    ref.ds.StudyTime = "093015.000000"
    ref.ds.SeriesDate = "20240501"
    ref.ds.SeriesTime = "093100.000000"
    ref.ds.AcquisitionDate = "20240501"
    ref.ds.AcquisitionTime = "093105.000000"
    if modality == "CT":
        ref.ds.KVP = "120"
        ref.ds.XRayTubeCurrent = "250"
        ref.ds.ConvolutionKernel = "LUNG"
        ref.ds.PatientPosition = "HFS"
    save_dicom(ref.ds, path)
    return ref.ds


class TestDicomWriter:
    def setup_method(self):
        self.dicom = Dicom()
        self.nii = nib.load(str(NII_FILE_PATH))
        data = Nifti.load_3d_array(self.nii)
        self.scaled = Nifti.scale_pixel_data(data, nib_nii=self.nii)
        self.nii2dcm_parameters = Nifti.get_nii2dcm_parameters(
            self.nii, scaled_pixels=self.scaled
        )

    def test_write_slice_and_pixel_roundtrip(self, tmp_path):
        dcm_writer.transfer_nii_hdr_series_tags(self.dicom, self.nii2dcm_parameters)
        dcm_writer.transfer_nii_hdr_instance_tags(
            self.dicom, self.nii2dcm_parameters, 9
        )
        out_path = dcm_writer.write_slice(
            self.dicom, self.scaled.pixel_array, 9, tmp_path
        )

        assert Path(out_path).name == "IM_0010.dcm"
        ds = pyd.dcmread(out_path)
        assert ds.InstanceNumber == 10
        assert ds.file_meta.MediaStorageSOPInstanceUID == ds.SOPInstanceUID
        assert ds.pixel_array.shape == (221, 180)
        np.testing.assert_array_equal(ds.pixel_array, self.scaled.pixel_array[:, :, 9].T)

    @pytest.mark.parametrize("charset", ["GB18030", "ISO_IR 192"])
    def test_transfer_chinese_ref_dicom_ct_and_generic(self, tmp_path, charset):
        ref_path = tmp_path / f"ref_{charset}.dcm"
        ref_orig = _create_chinese_ref_dicom(ref_path, modality="CT", charset=charset)
        ref_loaded = pyd.dcmread(str(ref_path))

        # Test CT reference transfer
        ct = DicomCT()
        orig_for_uid = ct.ds.FrameOfReferenceUID
        dcm_writer.transfer_ref_dicom_series_tags(ct, ref_loaded)
        out_ct = tmp_path / f"out_ct_{charset}.dcm"
        ct.save_as(str(out_ct))

        reloaded = pyd.dcmread(str(out_ct))
        assert reloaded.SpecificCharacterSet == "ISO_IR 192"
        assert str(reloaded.PatientName) == "张三^测试"
        assert reloaded.InstitutionName == "北京协和医院"
        assert reloaded.StudyDescription == "胸部CT平扫薄层重建"
        assert reloaded.SeriesDescription == "肺窗薄层1mm"
        assert reloaded.Manufacturer == "GE MEDICAL SYSTEMS"
        assert reloaded.StudyDate == "20240501"
        assert reloaded.StudyTime == "093015.000000"
        assert float(reloaded.KVP) == 120.0
        assert int(reloaded.XRayTubeCurrent) == 250
        assert reloaded.ConvolutionKernel == "LUNG"
        assert reloaded.PatientPosition == "HFS"
        assert reloaded.StudyInstanceUID == ref_orig.StudyInstanceUID
        # FrameOfReferenceUID NOT copied by default
        assert reloaded.FrameOfReferenceUID == orig_for_uid

        # Opt-in preserve_frame_of_reference=True
        ct2 = DicomCT()
        dcm_writer.transfer_ref_dicom_series_tags(
            ct2, ref_loaded, preserve_frame_of_reference=True
        )
        assert ct2.ds.FrameOfReferenceUID == ref_orig.FrameOfReferenceUID

        # Generic Dicom also transfers without AttributeError!
        generic = Dicom()
        dcm_writer.transfer_ref_dicom_series_tags(generic, ref_loaded)
        assert str(generic.ds.PatientName) == "张三^测试"
        assert generic.ds.StudyInstanceUID == ref_orig.StudyInstanceUID
