#!/bin/sh
# Очі згори: камера айфона на штативі, мак бере її як вебкамеру (Continuity Camera).
# Один ffmpeg пише повне відео зі звуком і двічі на секунду кладе свіжий кадр для Claude.
#
#   ./scripts/eyes.sh quest.mp4 /tmp/eye.jpg      запис + кадри, Ctrl+C зупиняє
#   ./scripts/eyes.sh --list                      які камери бачить мак
#
# Камера і мікрофон беруться за номером зі списку: CAM (типово 1), MIC (типово 0).
set -e

if [ "$1" = "--list" ]; then
  ffmpeg -hide_banner -f avfoundation -list_devices true -i "" 2>&1 | grep AVFoundation || true
  exit 0
fi

OUT=${1:?вкажи файл відео}
EYE=${2:?вкажи файл кадру}
CAM=${CAM:-1}
MIC=${MIC:-0}

exec ffmpeg -hide_banner -loglevel error -y \
  -f avfoundation -framerate 30 -video_size 1920x1080 -i "$CAM:$MIC" \
  -map 0:v -map 0:a -c:v h264_videotoolbox -b:v 10M -c:a aac -b:a 160k \
  -movflags +frag_keyframe+empty_moov "$OUT" \
  -map 0:v -vf fps=2,format=yuvj420p -q:v 3 -update 1 "$EYE"
