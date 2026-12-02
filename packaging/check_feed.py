"""Wait for matching authorized packages on the public signed channel."""

import base64
import json
from pathlib import Path
import sys
import time
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from tuf.ngclient import Updater


def main():
    identity = json.loads(Path(sys.argv[1]).read_bytes())
    version, channel = identity["version"], identity["channel"]
    tag = "v" + version + ("-beta" if channel == "beta" else "")
    marker = f"https://github.com/EchterAlsFake/unofficial-all4schools-app/releases/download/{tag}/desktop-feed.json"
    with urlopen(marker, timeout=30) as res:
        manifest = json.loads(base64.b64decode(json.load(res)["signed"], validate=True))
    origin = f"https://planstunde.echteralsfake.me/repo/planstunde/{channel}/"
    root = Path("packaging/channels/root.json").read_bytes()
    with TemporaryDirectory() as metadata:
        for attempt in range(45):
            client = Updater(metadata, origin + "metadata/", bootstrap=root)
            client.refresh()
            found = []
            for name in identity["packages"]:
                platform, arch = name.split(".")[0].split("-")[1:]
                target = client.get_targetinfo(f"{platform}/{arch}/installer")
                if target and target.custom["version"] == version:
                    if (target.custom["channel"] != channel or target.custom["app"] != "planstunde"
                            or target.hashes["sha256"] != manifest["packages"][name]):
                        raise ValueError(f"Unexpected signed identity for {name}")
                    found.append(name)
            if set(found) == set(identity["packages"]):
                print(f"Verified all selected {channel} packages at {version}")
                return
            if attempt < 44:
                time.sleep(20)
    raise SystemExit("Public signed channel did not converge within 15 minutes")


if __name__ == "__main__":
    main()
