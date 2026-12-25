# Run in every new terminal (bash or zsh):  source scripts/env.sh
# zsh has no BASH_SOURCE; there, $0 is the path of the sourced file.
LAB_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/.." && pwd)"
if [[ ! -f /opt/ros/humble/setup.bash ]]; then
  echo "ROS 2 Humble not found. See labs/00-setup/README.md" >&2
  return 1
fi
if [[ -n "$ZSH_VERSION" ]]; then
  source /opt/ros/humble/setup.zsh
else
  source /opt/ros/humble/setup.bash
fi
# Own domain and localhost only, so the labs never talk to another robot or project.
export ROS_DOMAIN_ID="${LAB_DOMAIN_ID:-43}"
export ROS_LOCALHOST_ONLY=1
export PYTHONNOUSERSITE=1
export PYTHONPATH="$LAB_ROOT:$PYTHONPATH"
if [[ -f "$LAB_ROOT/.venv/bin/activate" ]]; then
  source "$LAB_ROOT/.venv/bin/activate"
else
  echo "No .venv yet. Run: bash scripts/setup.sh" >&2
fi
