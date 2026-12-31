"""
IOD Module – SOP Common

C.12.1
https://dicom.nema.org/medical/Dicom/current/output/chtml/part03/sect_C.12.html#sect_C.12.1
"""

from hxoy_nii2dcm.module import Module


class SOPCommon(Module):

    def __init__(self):
        super().__init__()

        self.module_type = "SOPCommon"

        self.ds.SOPClassUID = ""
        self.ds.SOPInstanceUID = ""

        # ISO_IR 192 = UTF-8 (supports Chinese, English, and all Unicode characters losslessly)
        self.ds.SpecificCharacterSet = "ISO_IR 192"
        self.ds.InstanceCreationDate = ""
        self.ds.InstanceCreationTime = ""
        self.ds.InstanceCreatorUID = ""
