from pathlib import Path

import nibabel as nib
import numpy as np
import pytest

from hxoy_nii2dcm.nii import Nifti

NII_FILE_PATH = (
    Path(__file__).resolve().parent
    / "data"
    / "DicomMRISVR"
    / "t2-svr-atlas-35wk.nii.gz"
)
RAS_TO_LPS = np.array([-1.0, -1.0, 1.0], dtype=np.float64)


def _reconstruct_lps_from_dicom_params(params, i: int, j: int, k: int) -> np.ndarray:
    """Apply DICOM PS3.3 C.7.6.2.1.1 pixel-to-LPS equation for NIfTI voxel (i, j, k)."""
    # NIfTI (i, j, k) -> DICOM (row=j, col=i, slice=k)
    r, c = float(j), float(i)
    ipp = np.array([float(v) for v in params["ImagePositionPatient"][k]])
    iop = np.array([float(v) for v in params["ImageOrientationPatient"]])
    row_dir = iop[:3]  # increasing col c
    col_dir = iop[3:]  # increasing row r
    row_spacing = float(params["PixelSpacing"][0])  # delta_r
    col_spacing = float(params["PixelSpacing"][1])  # delta_c
    return ipp + c * col_spacing * row_dir + r * row_spacing * col_dir


class TestNifti:
    def setup_method(self):
        self.nii = nib.load(str(NII_FILE_PATH))

    def test_real_atlas_geometry_and_ras_to_lps(self):
        params = Nifti.get_nii2dcm_parameters(self.nii)
        # Atlas dim = (180, 221, 180) -> DICOM Rows=nY=221, Columns=nX=180
        assert params["Rows"] == 221
        assert params["Columns"] == 180
        assert params["NumberOfSlices"] == 180
        assert params["PixelSpacing"] == ["0.5", "0.5"]
        assert params["SliceThickness"] == "0.5"

        # Verify exact RAS+ -> LPS+ conversion with ZERO off-by-one shift
        # Atlas affine origin is (44.75, -57.25, -47.0) in RAS+ -> (-44.75, +57.25, -47.0) in LPS+
        ipp0 = [float(v) for v in params["ImagePositionPatient"][0]]
        np.testing.assert_allclose(ipp0, [-44.75, 57.25, -47.0], atol=1e-6)

        # Verify arbitrary voxel matches nibabel affine converted to LPS+
        for i, j, k in [(0, 0, 0), (179, 220, 179), (42, 117, 83)]:
            expected_lps = RAS_TO_LPS * (self.nii.affine @ np.array([i, j, k, 1.0]))[:3]
            got_lps = _reconstruct_lps_from_dicom_params(params, i, j, k)
            np.testing.assert_allclose(got_lps, expected_lps, atol=1e-5)

    def test_staticmethod_callable_on_instance(self):
        data = np.zeros((8, 10, 4), dtype=np.int16)
        nii = nib.Nifti1Image(data, np.eye(4))
        params = Nifti().get_nii2dcm_parameters(nii)
        assert params["Rows"] == 10
        assert params["Columns"] == 8

    @pytest.mark.parametrize(
        "name,affine",
        [
            (
                "coronal",
                np.array(
                    [
                        [0.48828125, 0.0, 0.0, -100.0],
                        [0.0, 0.0, 1.25, -50.0],
                        [0.0, 0.48828125, 0.0, -120.0],
                        [0.0, 0.0, 0.0, 1.0],
                    ]
                ),
            ),
            (
                "sagittal",
                np.array(
                    [
                        [0.0, 0.0, 0.7, -80.0],
                        [0.5, 0.0, 0.0, -90.0],
                        [0.0, 0.625, 0.0, -110.0],
                        [0.0, 0.0, 0.0, 1.0],
                    ]
                ),
            ),
            (
                "oblique_30deg",
                np.array(
                    [
                        [0.7 * np.cos(np.pi / 6), 0.0, -1.5 * np.sin(np.pi / 6), 12.345],
                        [0.0, 0.85, 0.0, -45.678],
                        [0.7 * np.sin(np.pi / 6), 0.0, 1.5 * np.cos(np.pi / 6), 67.891],
                        [0.0, 0.0, 0.0, 1.0],
                    ]
                ),
            ),
        ],
    )
    def test_coronal_sagittal_oblique_exact_lps_and_ds_limits(self, name, affine):
        vol = np.arange(8 * 10 * 6, dtype=np.float32).reshape((8, 10, 6))
        nii = nib.Nifti1Image(vol, affine)
        params = Nifti.get_nii2dcm_parameters(nii)

        # Verify unit direction cosines & orthogonality
        iop = np.array([float(v) for v in params["ImageOrientationPatient"]])
        assert np.isclose(np.linalg.norm(iop[:3]), 1.0, atol=1e-6)
        assert np.isclose(np.linalg.norm(iop[3:]), 1.0, atol=1e-6)
        assert np.isclose(np.dot(iop[:3], iop[3:]), 0.0, atol=1e-6)

        # Verify every DS string is <= 16 chars
        for ds_val in (
            params["PixelSpacing"]
            + params["ImageOrientationPatient"]
            + [params["SliceThickness"], params["SpacingBetweenSlices"]]
            + params["SliceLocation"]
            + [c for p in params["ImagePositionPatient"] for c in p]
        ):
            assert len(str(ds_val)) <= 16

        # Verify 3D voxel-to-LPS round-trip matches affine across all orientations
        for i, j, k in [(0, 0, 0), (7, 9, 5), (3, 4, 2)]:
            expected_lps = RAS_TO_LPS * (affine @ np.array([i, j, k, 1.0]))[:3]
            got_lps = _reconstruct_lps_from_dicom_params(params, i, j, k)
            np.testing.assert_allclose(got_lps, expected_lps, atol=1e-4)

    def test_dimension_validation(self):
        # Single-slice 3D and singleton-trailing 4D must succeed
        nii_single = nib.Nifti1Image(np.zeros((8, 6, 1), dtype=np.int16), np.eye(4))
        assert Nifti.get_nii2dcm_parameters(nii_single)["NumberOfSlices"] == 1

        nii_4d_single = nib.Nifti1Image(
            np.zeros((8, 6, 3, 1), dtype=np.int16), np.eye(4)
        )
        assert Nifti.get_nii2dcm_parameters(nii_4d_single)["NumberOfSlices"] == 3

        # 2D, true 4D (T>1), and 5D must raise ValueError
        for bad_shape in [(8, 6), (8, 6, 3, 2), (8, 6, 3, 1, 3)]:
            bad_nii = nib.Nifti1Image(np.zeros(bad_shape, dtype=np.int16), np.eye(4))
            with pytest.raises(ValueError):
                Nifti.get_nii2dcm_parameters(bad_nii)

    def test_window_center_midpoint_and_nan_sanitization(self):
        vol = np.full((6, 6, 3), 1000.0, dtype=np.float32)
        vol[0, 0, 0] = 1200.0
        vol[1, 1, 1] = np.nan
        nii = nib.Nifti1Image(vol, np.eye(4))
        params = Nifti.get_nii2dcm_parameters(nii, dicom_type="MR")
        # NaN filled with 0.0 -> range [0, 1200], midpoint=600, width=1200
        assert float(params["WindowCenter"]) == pytest.approx(600.0)
        assert float(params["WindowWidth"]) == pytest.approx(1200.0)

        # Shifted positive-only range [1000, 1200] -> midpoint MUST be 1100, NOT 100!
        vol_clean = np.full((6, 6, 3), 1000.0, dtype=np.float32)
        vol_clean[0, 0, 0] = 1200.0
        nii_clean = nib.Nifti1Image(vol_clean, np.eye(4))
        params_clean = Nifti.get_nii2dcm_parameters(nii_clean, dicom_type="MR")
        assert float(params_clean["WindowCenter"]) == pytest.approx(1100.0)
        assert float(params_clean["WindowWidth"]) == pytest.approx(200.0)
