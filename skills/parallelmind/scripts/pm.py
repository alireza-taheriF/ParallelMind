# /// script
# requires-python = ">=3.11"
# dependencies = ["pydantic>=2", "psutil", "httpx", "openpyxl", "defusedxml"]
# ///
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from parallelmind.cli import main
if __name__=='__main__':main()
