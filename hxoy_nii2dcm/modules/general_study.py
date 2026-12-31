"""
IOD Module – General Study

C.7.2.1
https://dicom.nema.org/medical/Dicom/current/output/chtml/part03/sect_C.7.2.html#sect_C.7.2.1
"""

from hxoy_nii2dcm.module import Module


class GeneralStudy(Module):

    def __init__(self):
        super().__init__()

        self.module_type = "GeneralStudy"

        self.ds.StudyInstanceUID = ""  # value assigned in Dicom.init_study_tags()
        self.ds.StudyDate = ""
        self.ds.StudyTime = ""
        self.ds.ReferringPhysicianName = ""
        self.ds.StudyID = ""
        self.ds.AccessionNumber = ""
        self.ds.StudyDescription = ""
