"""Tests for the HxoyNii2Dcm CLI entrypoint (__main__.py)."""

import nibabel as nib
import numpy as np
import pydicom as pyd
import pytest

from hxoy_nii2dcm.__main__ import cli


def _write_ct(path):
    hu = np.full((8, 10, 2), -1000, dtype=np.int16)
    hu[2:6, 2:8, :] = 50
    nib.save(nib.Nifti1Image(hu, np.eye(4)), str(path))


class TestCLI:
    def test_cli_accepts_hyphen_and_underscore_flags(self, tmp_path):
        nii_path = tmp_path / "scan.nii.gz"
        _write_ct(nii_path)

        # Hyphenated flags (documented in README) + auto-created output dir
        out1 = tmp_path / "out_hyphen"
        rc1 = cli([str(nii_path), str(out1), "--dicom-type", "CT", "--window", "lung", "-q"])
        assert rc1 == 0
        ds1 = pyd.dcmread(str(out1 / "IM_0001.dcm"))
        assert ds1.Modality == "CT"
        assert float(ds1.WindowCenter) == -600.0
        assert float(ds1.WindowWidth) == 1500.0

        # Underscore legacy flags + --signed
        out2 = tmp_path / "out_underscore"
        rc2 = cli([str(nii_path), str(out2), "--dicom_type", "CT", "--signed", "-q"])
        assert rc2 == 0
        ds2 = pyd.dcmread(str(out2 / "IM_0001.dcm"))
        assert ds2.PixelRepresentation == 1

    def test_cli_error_handling(self, tmp_path):
        # Missing input file -> SystemExit(2) from argparse error
        with pytest.raises(SystemExit) as exc:
            cli([str(tmp_path / "missing.nii.gz"), str(tmp_path / "out")])
        assert exc.value.code == 2

        # Wrong file extension
        bad_ext = tmp_path / "not_nifti.txt"
        bad_ext.write_text("hello")
        with pytest.raises(SystemExit) as exc2:
            cli([str(bad_ext), str(tmp_path / "out")])
        assert exc2.value.code == 2

        # Unsupported dicom type -> clean exit code 1 (no UnboundLocalError crash)
        nii_path = tmp_path / "scan.nii.gz"
        _write_ct(nii_path)
        rc = cli([str(nii_path), str(tmp_path / "out_bad"), "-d", "UNKNOWN", "-q"])
        assert rc == 1
