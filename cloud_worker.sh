#!/bin/bash
set -eu
cd /opt/vera-school-v2-20260917
R=/data/stu_01/workspace/live-runtime
if pgrep -f '[p]ython.*tools/run_live_isaac_worker_stable.py' >/dev/null || [ -n "$(ls -A "$R/active" "$R/inbox" | grep -vE '^(/|$)' || true)" ]; then
 echo 'Inspect worker and queue before starting'; exit 1
fi
for queue in "$R/relative-active" "$R/relative-inbox"; do
 if [ -d "$queue" ] && [ -n "$(ls -A "$queue")" ]; then
  echo 'Inspect pending relative jobs before starting'; exit 1
 fi
done
export VK_ICD_FILENAMES=/opt/vera-exhibit/nvidia-egl-icd.json PYTHONPATH=$PWD:/opt/vera-exhibit/web-env/lib/python3.12/site-packages OMNI_KIT_ALLOW_ROOT=1; export LD_LIBRARY_PATH=$(dirname $(find /isaac-sim/extscache -name libusd_hdx.so -print -quit)):${LD_LIBRARY_PATH:-}; nohup /isaac-sim/python.sh tools/run_live_isaac_worker_stable.py --scene complex_tabletop_v2 --device cpu --camera-frames 60 --idle-sleep-s 0.05 --stream-view-mode off --stream-camera-eye 1.65,-1.90,1.35 --stream-camera-target 0.40,0.00,0.30 --/app/headless=true --/persistent/isaac/asset_root/default=/opt/vera-exhibit/isaac-assets > logs/mobile-$(date +%s).log 2>&1 </dev/null & echo $!

