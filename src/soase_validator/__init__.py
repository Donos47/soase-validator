"""soase-validator: language tooling for Sins of a Solar Empire mod files."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("soase-validator")
except PackageNotFoundError:
    __version__ = "0+unknown"
