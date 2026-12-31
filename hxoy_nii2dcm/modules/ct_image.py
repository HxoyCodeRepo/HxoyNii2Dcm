"""
IOD Module – CT Image

C.8.2.1
https://dicom.nema.org/medical/Dicom/current/output/chtml/part03/sect_C.8.2.html#sect_C.8.2.1
"""

from hxoy_nii2dcm.module import Module


class CTImage(Module):

    def __init__(self, signed: bool = False):
        super().__init__()

        self.module_type = "CTImage"

        self.ds.ImageType = ["DERIVED", "SECONDARY", "AXIAL"]
        self.ds.SamplesPerPixel = 1
        self.ds.PhotometricInterpretation = "MONOCHROME2"

        self.ds.BitsAllocated = 16
        self.ds.BitsStored = 16
        self.ds.HighBit = 15
        self.ds.PixelRepresentation = 1 if signed else 0

        # Modality LUT defaults for CT Hounsfield Units (overridden per volume by scaler)
        self.ds.RescaleIntercept = "0" if signed else "-1024"
        self.ds.RescaleSlope = "1"
        self.ds.RescaleType = "HU"

        # Mandatory Type 2 & common CT acquisition attributes
        self.ds.KVP = ""
        self.ds.AcquisitionNumber = ""
        self.ds.DataCollectionDiameter = ""
        self.ds.ReconstructionDiameter = ""
        self.ds.DistanceSourceToDetector = ""
        self.ds.DistanceSourceToPatient = ""
        self.ds.GantryDetectorTilt = "0"
        self.ds.TableHeight = ""
        self.ds.RotationDirection = ""
        self.ds.ExposureTime = ""
        self.ds.XRayTubeCurrent = ""
        self.ds.Exposure = ""
        self.ds.FilterType = ""
        self.ds.GeneratorPower = ""
        self.ds.FocalSpots = ""
        self.ds.ConvolutionKernel = ""
