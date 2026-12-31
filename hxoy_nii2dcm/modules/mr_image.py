"""
IOD Module – MR Image

C.8.3.1
https://dicom.nema.org/medical/Dicom/current/output/chtml/part03/sect_C.8.3.html#sect_C.8.3.1
"""

from hxoy_nii2dcm.module import Module


class MRImage(Module):

    def __init__(self):
        super().__init__()

        self.module_type = "MRImage"

        # Valid 3-value MR ImageType (PS3.3 C.8.3.1.1.1)
        self.ds.ImageType = ["DERIVED", "SECONDARY", "OTHER"]

        self.ds.SamplesPerPixel = 1
        self.ds.PhotometricInterpretation = "MONOCHROME2"
        self.ds.PresentationLUTShape = "IDENTITY"

        # Full 16-bit storage so MRI values > 4095 are never truncated by PACS/viewers
        self.ds.BitsAllocated = 16
        self.ds.BitsStored = 16
        self.ds.HighBit = 15
        self.ds.PixelRepresentation = 0

        # Type 1 mandatory MR tags (non-empty)
        self.ds.ScanningSequence = "RM"  # Research Mode
        self.ds.SequenceVariant = "NONE"

        # Type 2 / Type 2C / Type 3 MR tags
        self.ds.ScanOptions = ""
        self.ds.MRAcquisitionType = ""
        self.ds.RepetitionTime = ""
        self.ds.EchoTime = ""
        self.ds.EchoTrainLength = ""
        self.ds.InversionTime = ""
        self.ds.TriggerTime = ""
        self.ds.SequenceName = ""
        self.ds.AngioFlag = ""
        self.ds.NumberOfAverages = ""
        self.ds.ImagingFrequency = ""
        self.ds.ImagedNucleus = ""
        self.ds.EchoNumbers = ""
        self.ds.MagneticFieldStrength = ""
        self.ds.NumberOfPhaseEncodingSteps = ""
        self.ds.PercentSampling = ""
        self.ds.PercentPhaseFieldOfView = ""
        self.ds.PixelBandwidth = ""
        self.ds.NominalInterval = ""
        self.ds.BeatRejectionFlag = ""
        self.ds.LowRRValue = ""
        self.ds.HighRRValue = ""
        self.ds.IntervalsAcquired = ""
        self.ds.IntervalsRejected = ""
        self.ds.PVCRejection = ""
        self.ds.SkipBeats = ""
        self.ds.HeartRate = ""
        self.ds.CardiacNumberOfImages = ""
        self.ds.TriggerWindow = ""
        self.ds.ReconstructionDiameter = ""
        self.ds.ReceiveCoilName = ""
        self.ds.TransmitCoilName = ""
        self.ds.InPlanePhaseEncodingDirection = ""
        self.ds.FlipAngle = ""
        self.ds.SAR = ""
        self.ds.VariableFlipAngleFlag = ""
        self.ds.dBdt = ""
        self.ds.TemporalPositionIdentifier = ""
        self.ds.NumberOfTemporalPositions = ""
        self.ds.TemporalResolution = ""
        self.ds.IsocenterPosition = ""
