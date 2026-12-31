"""
IOD Module – General Series

C.7.3.1
https://dicom.nema.org/medical/Dicom/current/output/chtml/part03/sect_C.7.3.html#sect_C.7.3.1
"""

from hxoy_nii2dcm.module import Module


class GeneralSeries(Module):

    def __init__(self):
        super().__init__()

        self.module_type = "GeneralSeries"

        self.ds.Modality = "OT"  # overridden by Dicom subclasses (CT, MR, etc.)
        self.ds.SeriesInstanceUID = ""  # value assigned in Dicom.init_series_tags()
        self.ds.SeriesNumber = ""  # value assigned in Dicom.init_series_tags()
        self.ds.SeriesDate = ""
        self.ds.SeriesTime = ""
        self.ds.SeriesDescription = ""
        self.ds.ProtocolName = "HxoyNii2Dcm"

        # PatientPosition (Type 2C for CT/MR; empty unless transferred or specified)
        self.ds.PatientPosition = ""
