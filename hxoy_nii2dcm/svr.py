"""
Classes for creating 3D MRI SVR (Slice-to-Volume Registration) DICOMs.
"""

from hxoy_nii2dcm.dcm import DicomMRI, default_temp_filename


class DicomMRISVR(DicomMRI):
    """
    Creates 3D Slice-to-Volume Registration reconstruction DICOM.
    """

    def __init__(self, filename: str = default_temp_filename):
        super().__init__(filename)

        self.ds.MRAcquisitionType = "3D"
        self.ds.ProtocolName = "SVRTK_RESEARCH_RECONSTRUCTION"
        self.ds.SeriesDescription = "SVRTK_RESEARCH_RECONSTRUCTION"

        # Exclude PatientPosition for reconstructed fetal SVR volumes without mutating base list
        self.attributes_to_transfer = [
            attr for attr in self.attributes_to_transfer if attr != "PatientPosition"
        ]
