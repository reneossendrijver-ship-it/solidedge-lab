import os
from pathlib import Path
ROOT = Path(__file__).resolve().parent
STATE = Path(os.environ.get("ND_STATE", ROOT))          # reports/ and STOP.flag live here
REPORTS = STATE / "reports"
IDEAS = ROOT / "ideas"
STOP = STATE / "STOP.flag"
