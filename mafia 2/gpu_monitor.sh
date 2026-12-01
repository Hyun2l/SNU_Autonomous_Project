#!/bin/bash
# 서버(spark)에서 실험하는 동안 GPU/메모리/전력을 5초마다 기록한다.
# 사용법 (서버에서, tmux 안에서):
#   tmux new -s gpu
#   bash gpu_monitor.sh > ~/Desktop/hyunho/gpu_log.csv
#   (Ctrl+b 누르고 d -> 화면만 빠져나오고 기록은 계속됨)
# 끝나면 Mac에서:
#   scp spark:~/Desktop/hyunho/gpu_log.csv runs/gpu_log.csv
# 주의: 다른 팀 날짜에는 다른 팀 작업도 섞여 기록되므로, 우리 사용일에 쓰는 것이 정확하다.
echo "epoch,gpu_util,mem_util,power_w,temp_c,mem_used_mb"
while true; do
  g=$(nvidia-smi --query-gpu=utilization.gpu,utilization.memory,power.draw,temperature.gpu \
      --format=csv,noheader,nounits 2>/dev/null | head -1 | tr -d ' []')
  m=$(free -m | awk '/^Mem:/ {print $3}')
  echo "$(date +%s),${g},${m}"
  sleep 5
done
