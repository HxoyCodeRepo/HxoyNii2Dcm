import re

import hxoy_nii2dcm
from hxoy_nii2dcm._version import __version__


class TestVersion:
    def test_version_exported_and_valid_semver(self):
        assert hxoy_nii2dcm.__version__ == __version__
        assert re.match(r"^\d+\.\d+\.\d+", __version__)
