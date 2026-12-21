import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
MODEL = os.getenv("LLM_MODEL", "deepseek-flash")
INPUT_PRICE = float(os.getenv("INPUT_PER_M", "2"))
OUTPUT_PRICE = float(os.getenv("OUTPUT_PER_M", "8"))
BUDGET = int(os.getenv("TOKEN_BUDGET", "12000"))
TIMEOUT = float(os.getenv("TIMEOUT_SECONDS", "60"))
MAX_HOPS = 4
REFUSAL = "现有资料不足，无法确认。"
