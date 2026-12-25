"""Lab 05: trigger simulated faults and watch the alerts.  python labs/05-telemetry/alerts.py"""
import argparse

from tools.dogclient import URL, DogClient


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=URL)
    with DogClient(parser.parse_args().url) as app:
        app.subscribe(battery=1, system=1)
        for fault in ("low_battery", "hot_motor", "clear"):
            app.request("sim.fault", name=fault)
            app.pump(2)
            print(f"\nfault={fault}  battery={app.telemetry['battery']['data']['percent']}%"
                  f"  cpu={app.telemetry['system']['data']['cpu']}%")
            for event in app.events:
                if event["name"] == "alert":
                    print("  alert", event["data"]["state"], event["data"]["code"])
            app.events.clear()


if __name__ == "__main__":
    main()
