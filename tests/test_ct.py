"""Dedicated tests for CT Hounsfield Unit preservation, windowing, and thin-slice geometry."""

import nibabel as nib
import numpy as np
import pydicom as pyd
import pytest

from hxoy_nii2dcm.dcm import CT_IMAGE_STORAGE_UID
from hxoy_nii2dcm.run import run_nii2dcm


def _make_ct_nifti(path, data, spacing=(0.48828125, 0.48828125, 0.625), axial=True):
    dx, dy, dz = spacing
    if axial:
        affine = np.array(
            [
                [-dx, 0.0, 0.0, 120.0],
                [0.0, -dy, 0.0, 120.0],
                [0.0, 0.0, dz, -200.0],
                [0.0, 0.0, 0.0, 1.0],
            ],
            dtype=np.float64,
        )
    else:
        affine = np.array(
            [
                [-dx, 0.0, 0.0, 120.0],
                [0.0, 0.0, dz, -100.0],
                [0.0, dy, 0.0, -150.0],
                [0.0, 0.0, 0.0, 1.0],
            ],
            dtype=np.float64,
        )
    nii = nib.Nifti1Image(data, affine)
    nib.save(nii, str(path))
    return affine


class TestCTConversion:
    def test_standard_ct_lossless_hu_roundtrip(self, tmp_path):
        # Realistic CT HU values covering air, lung, fat, water, soft tissue, bone
        hu_vol = np.full((16, 20, 4), -1000, dtype=np.int16)
        hu_vol[2:14, 2:18, :] = -700  # lung
        hu_vol[4:12, 4:16, :] = -100  # fat
        hu_vol[6:10, 6:14, :] = 0     # water
        hu_vol[7:9, 7:13, :] = 45     # soft tissue
        hu_vol[8, 8, :] = 1450        # cortical bone
        hu_vol[0, 0, 0] = -1024
        hu_vol[15, 19, 3] = 3071

        nii_path = tmp_path / "chest_ct.nii.gz"
        out_dir = tmp_path / "ct_dcm"
        _make_ct_nifti(nii_path, hu_vol)

        files = run_nii2dcm(nii_path, out_dir, dicom_type="CT")
        assert len(files) == 4

        for k, fp in enumerate(files):
            ds = pyd.dcmread(fp)
            assert ds.Modality == "CT"
            assert ds.SOPClassUID == CT_IMAGE_STORAGE_UID
            assert ds.file_meta.MediaStorageSOPClassUID == CT_IMAGE_STORAGE_UID
            assert ds.file_meta.MediaStorageSOPInstanceUID == ds.SOPInstanceUID
            assert list(ds.ImageType) == ["DERIVED", "SECONDARY", "AXIAL"]
            assert ds.RescaleType == "HU"
            assert float(ds.RescaleIntercept) == -1024.0
            assert float(ds.RescaleSlope) == 1.0
            assert ds.BitsAllocated == 16
            assert ds.BitsStored == 16
            assert ds.HighBit == 15
            assert ds.PixelRepresentation == 0
            assert "AcquisitionMatrix" not in ds

            # Default soft tissue window for HU CT
            assert float(ds.WindowCenter) == 40.0
            assert float(ds.WindowWidth) == 400.0

            # Exact sub-millimeter spacing preserved (NOT truncated to 2 decimals!)
            assert float(ds.PixelSpacing[0]) == pytest.approx(0.48828125)
            assert float(ds.PixelSpacing[1]) == pytest.approx(0.48828125)
            assert float(ds.SliceThickness) == pytest.approx(0.625)

            # Standard axial orientation IOP = [1, 0, 0, 0, 1, 0]
            np.testing.assert_allclose(
                [float(v) for v in ds.ImageOrientationPatient],
                [1.0, 0.0, 0.0, 0.0, 1.0, 0.0],
                atol=1e-6,
            )

            # Exact 0.0 HU pixel round-trip (DICOM (r,c) = NIfTI (c,r))
            reconstructed_hu = (
                ds.pixel_array.astype(np.float64) * float(ds.RescaleSlope)
                + float(ds.RescaleIntercept)
            )
            np.testing.assert_array_equal(reconstructed_hu, hu_vol[:, :, k].T)

    def test_extended_ct_range_with_metal_and_minus_2048(self, tmp_path):
        hu_vol = np.full((12, 12, 3), -2048, dtype=np.int16)
        hu_vol[4:8, 4:8, :] = 50
        hu_vol[5, 5, 1] = 12000  # metallic implant artifact

        nii_path = tmp_path / "metal_ct.nii.gz"
        out_dir = tmp_path / "metal_dcm"
        _make_ct_nifti(nii_path, hu_vol)

        files = run_nii2dcm(nii_path, out_dir, dicom_type="CT", window="bone")
        ds = pyd.dcmread(files[1])
        assert float(ds.RescaleIntercept) == -2048.0
        assert float(ds.RescaleSlope) == 1.0
        assert float(ds.WindowCenter) == 400.0
        assert float(ds.WindowWidth) == 1800.0

        reconstructed = (
            ds.pixel_array.astype(np.float64) * float(ds.RescaleSlope)
            + float(ds.RescaleIntercept)
        )
        np.testing.assert_array_equal(reconstructed, hu_vol[:, :, 1].T)

    def test_signed_ct_int16_mode(self, tmp_path):
        hu_vol = np.array([[[-1024, 0], [50, 3071]]], dtype=np.int16)
        nii_path = tmp_path / "signed_ct.nii.gz"
        out_dir = tmp_path / "signed_dcm"
        _make_ct_nifti(nii_path, hu_vol)

        files = run_nii2dcm(
            nii_path, out_dir, dicom_type="CT", signed=True, window="lung"
        )
        ds = pyd.dcmread(files[0])
        assert ds.PixelRepresentation == 1
        assert ds.pixel_array.dtype == np.int16
        assert float(ds.RescaleIntercept) == 0.0
        assert float(ds.RescaleSlope) == 1.0
        assert ds[0x0028, 0x0106].VR == "SS"
        assert int(ds.SmallestImagePixelValue) == -1024
        assert float(ds.WindowCenter) == -600.0
        assert float(ds.WindowWidth) == 1500.0
        np.testing.assert_array_equal(ds.pixel_array, hu_vol[:, :, 0].T)

    def test_coronal_ct_image_type_and_nan_handling(self, tmp_path):
        hu_vol = np.full((10, 10, 2), -500.0, dtype=np.float32)
        hu_vol[2, 2, 0] = np.nan
        hu_vol[5, 5, 1] = 800.0
        nii_path = tmp_path / "coronal_ct.nii.gz"
        out_dir = tmp_path / "coronal_dcm"
        _make_ct_nifti(nii_path, hu_vol, axial=False)

        files = run_nii2dcm(nii_path, out_dir, dicom_type="CT", window="-200,1000")
        ds = pyd.dcmread(files[0])
        assert list(ds.ImageType) == ["DERIVED", "SECONDARY", "OTHER"]
        assert float(ds.WindowCenter) == -200.0
        assert float(ds.WindowWidth) == 1000.0
        # NaN filled with -1024 HU -> stored 0 -> reconstructed -1024
        reconstructed = (
            ds.pixel_array.astype(np.float64) * float(ds.RescaleSlope)
            + float(ds.RescaleIntercept)
        )
        assert reconstructed[2, 2] == pytest.approx(-1024.0)
