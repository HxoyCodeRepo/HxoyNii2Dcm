"""
IOD Module – General Image

C.7.6.1
https://dicom.nema.org/medical/Dicom/current/output/chtml/part03/sect_C.7.6.html#sect_C.7.6.1
"""

from hxoy_nii2dcm.module import Module


class GeneralImage(Module):

    def __init__(self):
        super().__init__()

        self.module_type = "GeneralImage"

        self.ds.InstanceNumber = ""
        self.ds.ContentDate = ""
        self.ds.ContentTime = ""
        # PS3.3 C.7.6.1.1.2: Value 1 = ORIGINAL|DERIVED, Value 2 = PRIMARY|SECONDARY
        self.ds.ImageType = ["DERIVED", "SECONDARY"]

        # 00 = no lossy compression, 01 = lossy compression
        self.ds.LossyImageCompression = "00"
