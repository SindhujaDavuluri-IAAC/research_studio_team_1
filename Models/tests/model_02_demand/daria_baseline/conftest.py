from pathlib import Path
import sys

# The copied baseline package is separate from the active pipeline and imports as `demand`.
REFERENCE = Path(__file__).resolve().parents[3] / "model_02_demand" / "daria_reference" / "pipeline"
sys.path.insert(0, str(REFERENCE))

