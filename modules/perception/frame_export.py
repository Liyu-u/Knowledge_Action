"""Opt-in diagnostic export of the buffers used by one observation."""
from pathlib import Path
import json
import re
from tempfile import NamedTemporaryFile

import numpy as np


def write_frame(directory, rgb, depth, metadata):
    target = Path(directory)
    identifier = metadata["observation_id"]
    if not re.fullmatch(r"[a-zA-Z0-9_-]+",identifier):
        raise ValueError("invalid observation id")
    with NamedTemporaryFile(dir=target,suffix=".tmp",delete=False) as stream:
        staging = Path(stream.name)
        try:
            np.savez_compressed(stream,rgb=rgb,depth=depth,metadata=json.dumps(
                metadata,default=lambda obj:obj.tolist(),allow_nan=False))
            stream.close()
            staging.replace(target / f"{identifier}.npz")
        finally:
            stream.close()
            staging.unlink(missing_ok=True)
