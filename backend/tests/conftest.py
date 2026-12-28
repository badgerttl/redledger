import os
import tempfile

_test_data = tempfile.TemporaryDirectory(prefix="redledger-synthetic-")
os.environ["DATA_DIR"] = _test_data.name
