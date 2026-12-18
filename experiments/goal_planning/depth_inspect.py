"""Non-driving reader for a captured RGB-D bundle and calibration JSON."""
import argparse
import json
from pathlib import Path
import numpy as np

from integration.experimental.depth_table import measure_table


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle",type=Path)
    parser.add_argument("--calibration",type=Path)
    parser.add_argument("--surface-z", type=float, required=True)
    parser.add_argument("--grid-m",type=float,default=.01)
    parser.add_argument("--plane-tolerance-m",type=float,default=.008)
    args=parser.parse_args()
    with np.load(args.bundle,allow_pickle=False) as bundle:
        camera=json.loads(args.calibration.read_text(encoding="utf-8-sig") if args.calibration
                          else bundle["metadata"].item())
        depth=bundle["depth"]
        rgb=bundle["rgb"]
        if rgb.ndim!=3 or rgb.shape[:2]!=depth.shape or rgb.shape[2] not in (3,4):
            raise ValueError("RGB 与深度尺寸不同")
        result=measure_table(depth,camera,surface_z=args.surface_z,grid_m=args.grid_m,
                             plane_tolerance_m=args.plane_tolerance_m)
    print(json.dumps(result,ensure_ascii=False))


if __name__=="__main__":
    main()
