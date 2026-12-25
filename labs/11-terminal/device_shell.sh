#!/usr/bin/env bash
# The simulated "remote shell" of one robot: a short list of fixed commands, not a real shell.
# On a real robot this would be `login`, or `ssh robot@address`.
name=$1
export ROS_DOMAIN_ID=$2 ROS_LOCALHOST_ONLY=1
trap '' INT

echo "Connected to $name as ${TTYD_USER:-unknown} (simulated device)"
echo "Commands: nodes  topics  status  battery  disk  help  exit"
while read -r -e -p "$name> " line; do
  history -s -- "$line"
  case "$line" in
    nodes)   timeout 8 ros2 node list --no-daemon --spin-time 2 ;;
    topics)  timeout 8 ros2 topic list --no-daemon --spin-time 2 ;;
    status)  timeout 5 ros2 topic echo --once /dog/status std_msgs/msg/String || echo "no answer: is the board of $name running?" ;;
    battery) timeout 5 ros2 topic echo --once --field percentage /dog/battery_state sensor_msgs/msg/BatteryState || echo "no answer: is the board of $name running?" ;;
    disk)    df -h / ;;
    help)    echo "nodes  topics  status  battery  disk  help  exit" ;;
    exit)    exit 0 ;;
    "")      ;;
    *)       echo "not allowed: only the listed commands work here" ;;
  esac
done
