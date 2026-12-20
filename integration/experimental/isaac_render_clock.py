"""Read simulation time from the existing RTX render product."""

from collections.abc import Mapping
from math import isfinite


def attach_render_clock(sensor, *, registry=None):
    """Return a nanosecond clock driven by the camera render product.

    Call on the Isaac thread. Return None while the annotator has no sample.
    This clock tracks rendering in simulation time, including timeline resets.
    """
    if registry is None:
        from omni.replicator.core import AnnotatorRegistry

        registry = AnnotatorRegistry
    product = sensor._hydra_texture.path
    clock = registry.get_annotator("IsaacReadSimulationTime")
    clock.attach(product)

    def read():
        data = clock.get_data()
        if isinstance(data, Mapping):
            data = data.get("simulationTime", data.get("data"))
        try:
            # NumPy accepts scalar and size-one arrays via item().
            seconds = float(data.item() if hasattr(data, "item") else data)
        except (TypeError, ValueError, OverflowError):
            return None
        if not isfinite(seconds) or seconds < 0:
            return None
        return round(seconds * 1_000_000_000)

    return read
