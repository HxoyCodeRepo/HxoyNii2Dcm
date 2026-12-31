"""
IOD Module – Image Pixel

C.7.6.3
https://dicom.nema.org/medical/Dicom/current/output/chtml/part03/sect_C.7.6.3.html
"""

from hxoy_nii2dcm.module import Module


class ImagePixel(Module):

    def __init__(self):
        super().__init__()

        self.module_type = "ImagePixel"

        self.ds.SamplesPerPixel = 1
        self.ds.PhotometricInterpretation = "MONOCHROME2"
        self.ds.Rows = 0
        self.ds.Columns = 0

        # Full 16-bit unsigned defaults matching scaled uint16 pixel data
        self.ds.BitsAllocated = 16
        self.ds.BitsStored = 16
        self.ds.HighBit = 15
        self.ds.PixelRepresentation = 0
