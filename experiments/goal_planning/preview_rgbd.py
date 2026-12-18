"""Replay an observed RGB-D bundle and a recorded relation intent."""
import argparse
import json
from pathlib import Path

import numpy as np

from integration.experimental.anonymous_scene import anonymize
from integration.experimental.depth_preview import preview_with_depth


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle",type=Path)
    parser.add_argument("observation",type=Path)
    parser.add_argument("intent",type=Path,help="JSON with instruction and model fields")
    parser.add_argument("--surface-z",type=float,required=True)
    parser.add_argument("--right-axis",choices=("x","y"),required=True)
    parser.add_argument("--right-sign",type=int,choices=(-1,1),required=True)
    parser.add_argument("--grid-m",type=float,default=.012)
    parser.add_argument("--tolerance-m",type=float,default=.006)
    parser.add_argument("--margin-m",type=float,default=.002)
    args=parser.parse_args()
    observation=json.loads(args.observation.read_bytes())
    intent=json.loads(args.intent.read_bytes())
    scene,_=anonymize(observation,42)
    with np.load(args.bundle,allow_pickle=False) as bundle:
        result=preview_with_depth(intent["instruction"],intent["model"],scene,
                                  ("x","y").index(args.right_axis),args.right_sign,
                                  observation_id=observation["quality"]["observation_id"],
                                  depth=bundle["depth"],camera=json.loads(bundle["metadata"].item()),
                                  surface_z=args.surface_z,grid_m=args.grid_m,
                                  tolerance_m=args.tolerance_m,margin=args.margin_m)
    print(json.dumps(result,ensure_ascii=False))


if __name__=="__main__":
    main()
