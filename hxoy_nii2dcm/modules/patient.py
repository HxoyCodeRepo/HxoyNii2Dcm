"""
IOD Module – Patient

C.7.1.1
https://dicom.nema.org/medical/Dicom/current/output/chtml/part03/sect_C.7.html#sect_C.7.1.1
"""

from hxoy_nii2dcm.module import Module


class Patient(Module):

    def __init__(self):
        super().__init__()

        self.module_type = "PatientModule"

        # Type 2 mandatory tags left empty by default to avoid synthetic PACS collisions
        self.ds.PatientName = ""
        self.ds.PatientID = ""
        self.ds.PatientBirthDate = ""
        self.ds.PatientSex = ""
