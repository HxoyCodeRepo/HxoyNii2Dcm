from pathlib import Path

import nibabel as nib
import numpy as np
import pydicom as pyd
import pytest

from hxoy_nii2dcm.dcm import DicomCT
from hxoy_nii2dcm.run import run_nii2dcm
from hxoy_nii2dcm.utils import save_dicom

NII_FILE_PATH = (
    Path(__file__).resolve().parent
    / "data"
    / "DicomMRISVR"
    / "t2-svr-atlas-35wk.nii.gz"
)
NUM_DICOM_FILES = 180


class TestRun:
    @pytest.mark.parametrize(
        "dicom_type, expected_modality",
        [
            (None, "OT"),
            ("SC", "OT"),
            ("MR", "MR"),
            ("MRI", "MR"),
            ("SVR", "MR"),
        ],
    )
    def test_run_atlas_modalities(self, tmp_path, dicom_type, expected_modality):
        out_dir = tmp_path / f"out_{dicom_type}"
        written = run_nii2dcm(NII_FILE_PATH, out_dir, dicom_type=dicom_type)
        assert len(written) == NUM_DICOM_FILES

        ds1 = pyd.dcmread(written[0])
        ds2 = pyd.dcmread(written[1])
        assert ds1.Modality == expected_modality
        assert ds1.SOPInstanceUID != ds2.SOPInstanceUID
        assert ds1.file_meta.MediaStorageSOPInstanceUID == ds1.SOPInstanceUID
        assert ds2.file_meta.MediaStorageSOPInstanceUID == ds2.SOPInstanceUID
        # Even generic SC mode must yield readable pixel_array!
        assert ds1.pixel_array.shape == (221, 180)

    def test_mri_over_12bit_no_truncation(self, tmp_path):
        vol = np.array([[[0, 4095], [4096, 12500]]], dtype=np.uint16)
        nii_path = tmp_path / "mri_16bit.nii.gz"
        nib.save(nib.Nifti1Image(vol, np.eye(4)), str(nii_path))

        files = run_nii2dcm(nii_path, tmp_path / "out", dicom_type="MR")
        ds = pyd.dcmread(files[0])
        assert ds.BitsStored == 16
        assert ds.HighBit == 15
        np.testing.assert_array_equal(ds.pixel_array, vol[:, :, 0].T)

    def test_float_0_1_and_negative_mri_precision(self, tmp_path):
        # Sub-unit [0, 0.5] float volume (e.g. ADC/probability map) must NOT collapse to zeros
        vol_unit = np.linspace(0.0, 0.5, 24, dtype=np.float32).reshape((4, 3, 2))
        nii_unit = tmp_path / "unit.nii.gz"
        nib.save(nib.Nifti1Image(vol_unit, np.eye(4)), str(nii_unit))

        files = run_nii2dcm(nii_unit, tmp_path / "out_unit", dicom_type="MR")
        ds = pyd.dcmread(files[0])
        assert ds.VOILUTFunction == "LINEAR_EXACT"
        reconstructed = (
            ds.pixel_array.astype(np.float64) * float(ds.RescaleSlope)
            + float(ds.RescaleIntercept)
        )
        np.testing.assert_allclose(reconstructed, vol_unit[:, :, 0].T, atol=1e-4)

        # Negative float volume [-2.5, 5.5] must NOT underflow wrap-around
        vol_neg = np.linspace(-2.5, 5.5, 24, dtype=np.float32).reshape((4, 3, 2))
        nii_neg = tmp_path / "neg.nii.gz"
        nib.save(nib.Nifti1Image(vol_neg, np.eye(4)), str(nii_neg))

        files_neg = run_nii2dcm(nii_neg, tmp_path / "out_neg", dicom_type="MR")
        ds_neg = pyd.dcmread(files_neg[1])
        reconstructed_neg = (
            ds_neg.pixel_array.astype(np.float64) * float(ds_neg.RescaleSlope)
            + float(ds_neg.RescaleIntercept)
        )
        np.testing.assert_allclose(reconstructed_neg, vol_neg[:, :, 1].T, atol=1e-3)

    def test_unsupported_dicom_type_raises_value_error(self, tmp_path):
        nii_path = tmp_path / "tiny.nii.gz"
        nib.save(
            nib.Nifti1Image(np.zeros((4, 4, 2), dtype=np.int16), np.eye(4)),
            str(nii_path),
        )
        with pytest.raises(ValueError, match="Unsupported dicom_type"):
            run_nii2dcm(nii_path, tmp_path / "out", dicom_type="INVALID_MODALITY")

    def test_run_with_ref_dicom_end_to_end(self, tmp_path):
        ref = DicomCT()
        ref.ds.PatientName = "李四^测试"
        ref.ds.KVP = "100"
        ref_path = tmp_path / "ref.dcm"
        save_dicom(ref.ds, ref_path)

        hu_vol = np.full((6, 8, 2), -1000, dtype=np.int16)
        hu_vol[2:4, 2:6, :] = 60
        nii_path = tmp_path / "ct.nii.gz"
        nib.save(nib.Nifti1Image(hu_vol, np.eye(4)), str(nii_path))

        files = run_nii2dcm(
            nii_path, tmp_path / "out_ref", dicom_type="CT", ref_dicom_file=ref_path
        )
        ds = pyd.dcmread(files[0])
        assert str(ds.PatientName) == "李四^测试"
        assert float(ds.KVP) == 100.0
        assert ds.StudyInstanceUID == ref.ds.StudyInstanceUID

    def test_constant_wide_range_and_strict_pydicom_validation(self, tmp_path):
        # Constant volume must produce WindowWidth >= 1 (never 0)
        vol_const = np.full((6, 6, 2), -1000, dtype=np.int16)
        nii_const = tmp_path / "const.nii.gz"
        nib.save(nib.Nifti1Image(vol_const, np.eye(4)), str(nii_const))
        files_c = run_nii2dcm(nii_const, tmp_path / "out_const", dicom_type="CT")
        ds_c = pyd.dcmread(files_c[0])
        assert float(ds_c.WindowWidth) >= 1.0

        # Extreme dynamic range > 65535 must scale cleanly without US overflow
        vol_wide = np.array([[[0.0, 50000.0], [100000.0, 200000.0]]], dtype=np.float32)
        nii_wide = tmp_path / "wide.nii.gz"
        nib.save(nib.Nifti1Image(vol_wide, np.eye(4)), str(nii_wide))
        files_w = run_nii2dcm(nii_wide, tmp_path / "out_wide", dicom_type="MR")
        ds_w0 = pyd.dcmread(files_w[0])
        ds_w1 = pyd.dcmread(files_w[1])
        # Per-slice extrema: slice 0 max=100000 (->32768), slice 1 max=200000 (->65535)
        assert int(ds_w0.LargestImagePixelValue) == 32768
        assert int(ds_w1.LargestImagePixelValue) == 65535
        reconstructed = (
            ds_w0.pixel_array.astype(np.float64) * float(ds_w0.RescaleSlope)
            + float(ds_w0.RescaleIntercept)
        )
        np.testing.assert_allclose(reconstructed, vol_wide[:, :, 0].T, atol=5.0)

        # Verify strict pydicom RAISE mode accepts written CT, MR, SVR, SC datasets
        prev_read = pyd.config.settings.reading_validation_mode
        prev_write = pyd.config.settings.writing_validation_mode
        try:
            pyd.config.settings.reading_validation_mode = pyd.config.RAISE
            pyd.config.settings.writing_validation_mode = pyd.config.RAISE
            for dtype in ("CT", "MR", "SVR", None):
                out = tmp_path / f"strict_{dtype}"
                out_files = run_nii2dcm(nii_const, out, dicom_type=dtype)
                strict_ds = pyd.dcmread(out_files[0])
                assert strict_ds.pixel_array.shape == (6, 6)
        finally:
            pyd.config.settings.reading_validation_mode = prev_read
            pyd.config.settings.writing_validation_mode = prev_write
