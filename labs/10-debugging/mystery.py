"""Lab 10: four bug reports with a hidden cause. Diagnose from the symptoms.

python labs/10-debugging/mystery.py 1            (board and gateway running)
python labs/10-debugging/mystery.py 1 --reveal
"""
import argparse
import sys
from pathlib import Path

from tools.fault_proxy import running
from tools.harness import free_port

sys.path.insert(0, str(Path(__file__).parent))
from probe import probe, show  # noqa: E402

CASES = {
    1: ("'The dog walks jerkily.'", dict(stall_every=1.5, stall=0.9), 0.0,
        "The link stalls for 0.9 s every 1.5 s (Wi-Fi roaming). The deadman stops the robot and "
        "late commands expire."),
    2: ("'The joystick does nothing, but the screen updates fine.'", {}, -0.8,
        "The app's clock offset is wrong by -0.8 s, so every command is already expired. "
        "RTT is small: it is not the network."),
    3: ("'The log shows every command answered twice.'", dict(duplicate=0.4), 0.0,
        "Messages are duplicated. The gateway does not execute a repeated id again."),
    4: ("'Nothing moves in the field, fine in the office.'", dict(delay=0.7), 0.0,
        "0.7 s delay each way. Commands expire (0.5 s) before they arrive. Look at the RTT."),
}


def run(case, target="ws://127.0.0.1:8100/ws"):
    _, faults, skew, _ = CASES[case]
    with running(free_port(), target, **faults) as url:
        return probe(url, skew=skew)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("case", type=int, choices=CASES)
    parser.add_argument("--reveal", action="store_true")
    args = parser.parse_args()
    title, _, _, answer = CASES[args.case]
    if args.reveal:
        print(answer)
    else:
        print(f"Bug report: {title}\nMeasuring...")
        show(run(args.case))
        print("What is wrong? Check your idea, then run again with --reveal.")
