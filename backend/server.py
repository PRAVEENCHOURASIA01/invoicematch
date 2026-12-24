import os
from pathlib import Path

from invoicematch.api.app import create_app

HERE = Path(__file__).parent
os.environ.setdefault("CONFIG_FOLDER", str(HERE / "config"))
os.environ.setdefault("SAMPLE_FOLDER", str(HERE / "sample"))

app = create_app()
