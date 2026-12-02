"""Prepare the frozen device graph for a managed browser causal observation."""

from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit
from urllib.request import build_opener


def load_device():
    spec = spec_from_file_location("browser_device_frozen", Path(__file__).with_name("device-closed-loop.py"))
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    config = json.loads(sys.stdin.readline())
    address = urlsplit(config["backend"])
    if address.scheme != "http" or address.hostname != "127.0.0.1" or address.path not in ("", "/"):
        raise ValueError("A loopback managed backend is required")
    device = load_device()

    class ManagedProduct(device.JVM.Product):
        def __init__(self):
            self.address = config["backend"].rstrip("/")
            self.client = build_opener()
            self.client.addheaders = [("Cookie", config["credential"])]

    protocol = device.Protocol()
    try:
        product = ManagedProduct()
        scenes = device.seed(product, protocol)
        run = product.call("POST", f"/scenarios/{scenes['pure']}/runs", {})["id"]
        print(json.dumps({"run": run, "scene": scenes["pure"], "rules": scenes["rules"],
                          "operator": device.AUTHORITY["operator"]}), flush=True)
        if sys.stdin.readline().strip() != "finish":
            raise ValueError("The managed browser did not finish its device observation")
        if protocol.operations or protocol.violations or protocol.mcp:
            raise AssertionError("The pure ECA causality control contacted a model or MCP provider")
    finally:
        protocol.close()


if __name__ == "__main__":
    main()
