"""Local operator report. Never publish team billing data to public CI."""
import json
import subprocess
from decimal import Decimal

from snapshot_config import TARGETS


def estimate(droplets):
    names = {v["name"] for v in TARGETS.values()}
    prices = {}
    for host in droplets:
        name = host["name"]
        if name in names:
            if name in prices:
                raise ValueError("Duplicate managed Droplet")
            prices[name] = Decimal(str(host["size"]["price_monthly"]))
    if prices.keys() != names:
        raise ValueError("Missing managed Droplet")
    return prices


if __name__ == "__main__":
    hosts = json.loads(subprocess.check_output(["doctl", "compute", "droplet", "list", "-o", "json"], timeout=60))
    prices = estimate(hosts)
    for label, rate in prices.items():
        print(f"{label}  ${rate:.2f}/month")
    print(f"Managed compute only  ${sum(prices.values()):.2f}/month")
    print("Excludes taxes, transfers, storage, backups and managed databases.")
