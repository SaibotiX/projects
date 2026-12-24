"""Settings, all from the environment, so that an MCP client configures the server in one place."""
import os
from pathlib import Path


def home():
    default = Path(__file__).resolve().parent.parent / ".state"
    path = Path(os.environ.get("RINGPASS_HOME") or default)
    path.mkdir(parents=True, exist_ok=True)
    return path


def daemon_url():
    return os.environ.get("RINGPASS_DAEMON", "http://127.0.0.1:18081")


def wallet_url():
    return os.environ.get("RINGPASS_WALLET", "http://127.0.0.1:18083")


def wallet_login():
    """"user:password", as given to monero-wallet-rpc --rpc-login."""
    return os.environ.get("RINGPASS_WALLET_LOGIN")


def socks():
    """"host:port" of a SOCKS5 proxy such as Tor, or None to connect directly."""
    return os.environ.get("RINGPASS_SOCKS")


def min_crowd():
    return int(os.environ.get("RINGPASS_MIN_CROWD", "32"))
