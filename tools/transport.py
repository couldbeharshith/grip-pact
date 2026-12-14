"""Use an isolated OpenSSH configuration for the local VMware guest."""

from pathlib import Path


def ssh(alias):
    config = Path.home() / "GripPactVM" / "ssh.conf"
    return [
        "ssh",
        "-oBatchMode=yes",
        *(["-F", str(config)] if alias == "gp-local" else []),
        alias,
    ]
