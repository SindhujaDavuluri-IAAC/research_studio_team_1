"""Roofscapes (Re)Powered research pipeline."""

from pathlib import Path

# Keep established ``pipeline.step_*`` imports and serialized model class paths
# working while the stage source files live with their model area.
_model_root = Path(__file__).resolve().parent.parent / 'models'
for _area in ('model_01_solar', 'model_02_demand', 'model_03_sharing_and_investment'):
    __path__.append(str(_model_root / _area))

__version__ = '0.1.0'

from ._artifact_compat import install as _install_artifact_aliases

_install_artifact_aliases()
