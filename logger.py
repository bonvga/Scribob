import logging
from paths import log_path

logging.basicConfig(
    filename=log_path(),
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    encoding="utf-8",
)

log = logging.getLogger("LocalDictation")
