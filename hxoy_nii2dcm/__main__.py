"""
HxoyNii2Dcm entrypoint and command line interface (CLI).
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path
import sys
from typing import Optional, Sequence

from hxoy_nii2dcm._version import __version__
from hxoy_nii2dcm.run import SUPPORTED_DICOM_TYPES, run_nii2dcm
from hxoy_nii2dcm.utils import WINDOW_PRESETS


def _build_parser() -> argparse.ArgumentParser:
    presets = ", ".join(sorted(WINDOW_PRESETS.keys()))
    parser = argparse.ArgumentParser(
        prog="HxoyNii2Dcm",
        description="HxoyNii2Dcm - Convert 3D NIfTI (.nii/.nii.gz) files to DICOM Series",
    )

    parser.add_argument(
        "input_file",
        type=str,
        help="[.nii/.nii.gz] Input 3D NIfTI file path",
    )
    parser.add_argument(
        "output_dir",
        type=str,
        help="[directory] Output directory for DICOM slices (created if absent)",
    )
    parser.add_argument(
        "-d",
        "--dicom-type",
        "--dicom_type",
        dest="dicom_type",
        type=str,
        default=None,
        help=(
            f"Target DICOM modality ({', '.join(SUPPORTED_DICOM_TYPES)}). "
            "Defaults to Secondary Capture (SC) if omitted."
        ),
    )
    parser.add_argument(
        "-r",
        "--ref-dicom",
        "--ref_dicom",
        dest="ref_dicom",
        type=str,
        default=None,
        help="[.dcm] Reference DICOM file for Study/Series/Patient metadata transfer",
    )
    parser.add_argument(
        "-w",
        "--window",
        type=str,
        default=None,
        help=(
            "Display window as 'WC,WW' (e.g. '40,400'), 'auto', or a CT preset: "
            f"{presets}. Defaults to soft_tissue (40,400) for HU CT, auto otherwise."
        ),
    )
    parser.add_argument(
        "--signed",
        action="store_true",
        help="Store signed int16 pixel data (PixelRepresentation=1) instead of uint16 + RescaleIntercept.",
    )
    parser.add_argument(
        "--preserve-for",
        dest="preserve_for",
        action="store_true",
        help="Preserve FrameOfReferenceUID from --ref-dicom (only use if geometry matches).",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Suppress informational log messages.",
    )
    parser.add_argument(
        "-v",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def _is_nifti_path(path: Path) -> bool:
    name_lower = path.name.lower()
    return name_lower.endswith(".nii") or name_lower.endswith(".nii.gz")


def cli(args: Optional[Sequence[str]] = None) -> int:
    """
    Run HxoyNii2Dcm via command line.
    """
    parser = _build_parser()
    parsed = parser.parse_args(sys.argv[1:] if args is None else list(args))

    logging.basicConfig(
        level=logging.WARNING if parsed.quiet else logging.INFO,
        format="%(levelname)s: %(message)s",
    )

    input_file = Path(parsed.input_file)
    output_dir = Path(parsed.output_dir)
    ref_dicom_file = Path(parsed.ref_dicom) if parsed.ref_dicom is not None else None

    if not input_file.is_file():
        parser.error(f"Input file '{input_file}' not found or is not a file.")

    if not _is_nifti_path(input_file):
        parser.error(
            f"Input file '{input_file}' must have a .nii or .nii.gz extension."
        )

    if output_dir.exists() and not output_dir.is_dir():
        parser.error(f"Output path '{output_dir}' exists and is not a directory.")

    if ref_dicom_file is not None and not ref_dicom_file.is_file():
        parser.error(
            f"Reference DICOM file '{ref_dicom_file}' not found or is not a file."
        )

    try:
        run_nii2dcm(
            input_nii_path=input_file,
            output_dcm_path=output_dir,
            dicom_type=parsed.dicom_type,
            ref_dicom_file=ref_dicom_file,
            window=parsed.window,
            signed=parsed.signed,
            preserve_frame_of_reference=parsed.preserve_for,
        )
    except (ValueError, FileNotFoundError, NotADirectoryError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(cli())
