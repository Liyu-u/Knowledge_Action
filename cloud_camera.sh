#!/bin/bash
set -eu
if pgrep -f '[f]fmpeg.*ka-mobile/current.jpg' >/dev/null; then exit 1; fi
mkdir -p /root/ka-mobile; nohup ffmpeg -nostdin -loglevel error -rtsp_transport tcp -i rtsp://127.0.0.1:18556/stream -vf fps=3,scale=768:-2 -update 1 -atomic_writing 1 -y /root/ka-mobile/current.jpg </dev/null >/root/ka-mobile/frame.log 2>&1 & echo $!
