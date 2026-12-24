"""Private Tor network on 127.0.0.1, to try onion services without the live network.

    python3 private_net.py --dir /dev/shm/<new folder> --port <first of 20 free ports> \
        [--onion <local port of your service>]

Three directory authorities and three relays run until this program gets SIGINT or SIGTERM. When the
network carries traffic it prints one JSON line: the SOCKS port of a client, and the onion address
that leads to your service on port 80. Nothing here contacts the live Tor network.

Tor refuses folders that others can read, which is every folder on an exFAT drive, so use /dev/shm.
"""
import argparse, json, os, re, signal, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
TOR = os.path.join(HERE, "tor")
ENV = {**os.environ, "LD_LIBRARY_PATH": HERE}
BASE = """TestingTorNetwork 1
DataDirectory {dir}
Log notice file {dir}/log
ShutdownWaitLength 0
PathsNeededToBuildCircuits 0.67
"""
RELAY = """Nickname {name}
Address 127.0.0.1
ORPort 127.0.0.1:{orport}
AssumeReachable 1
SocksPort 0
ExitRelay 1
ExitPolicy accept 127.0.0.0/8:*
ExitPolicyRejectPrivate 0
ContactInfo private-test-network
"""
AUTHORITY = """AuthoritativeDirectory 1
V3AuthoritativeDirectory 1
DirPort 127.0.0.1:{dirport}
TestingV3AuthInitialVotingInterval 20
TestingV3AuthInitialVoteDelay 4
TestingV3AuthInitialDistDelay 4
V3AuthVotingInterval 20
V3AuthVoteDelay 4
V3AuthDistDelay 4
TestingDirAuthVoteExit *
TestingDirAuthVoteGuard *
TestingDirAuthVoteHSDir *
TestingMinExitFlagThreshold 0
MinUptimeHidServDirectoryV2 0
"""


def run(args, stdin=None):
    done = subprocess.run(args, input=stdin, env=ENV, capture_output=True, text=True)
    if done.returncode:
        sys.exit(f"{args[0]} failed: {done.stdout}{done.stderr}")
    return done.stdout


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dir", required=True)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--onion", type=int)
    p.add_argument("--timeout", type=int, default=240)
    a = p.parse_args()
    root = os.path.abspath(a.dir)
    os.makedirs(root, mode=0o700)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

    authorities, configs = [], {}
    for i in range(6):
        name, d = f"node{i}", f"{root}/node{i}"
        os.makedirs(d + "/keys", mode=0o700)
        orport, dirport = a.port + 1 + 2 * i, a.port + 2 + 2 * i
        text = BASE.format(dir=d) + RELAY.format(name=name, orport=orport)
        if i < 3:
            k = d + "/keys/authority_"
            run([os.path.join(HERE, "tor-gencert"), "--create-identity-key", "--passphrase-fd", "0",
                 "-i", k + "identity_key", "-s", k + "signing_key", "-c", k + "certificate",
                 "-m", "12", "-a", f"127.0.0.1:{dirport}"], "test\n")
            v3 = re.search(r"^fingerprint (\w+)", open(k + "certificate").read(), re.M)[1]
            with open(d + "/fingerprint.torrc", "w") as f:
                f.write(f"DataDirectory {d}\n" + RELAY.format(name=name, orport=orport))
            run([TOR, "-f", d + "/fingerprint.torrc", "--list-fingerprint"])
            fp = read(d + "/fingerprint").split()[1]
            authorities.append(f"DirAuthority {name} orport={orport} no-v2 v3ident={v3} "
                               f"127.0.0.1:{dirport} {fp}\n")
            text += AUTHORITY.format(dirport=dirport)
        configs[name] = text
    os.makedirs(root + "/client", mode=0o700)
    client = BASE.format(dir=root + "/client") + f"SocksPort 127.0.0.1:{a.port}\n"
    if a.onion:
        client += f"HiddenServiceDir {root}/client/onion\nHiddenServicePort 80 127.0.0.1:{a.onion}\n"
    configs["client"] = client

    children = []
    try:
        for name, text in configs.items():
            path = f"{root}/{name}/torrc"
            with open(path, "w") as f:
                f.write(text + "".join(authorities))
            children.append(subprocess.Popen([TOR, "-f", path, "--quiet"], env=ENV))
        deadline = time.time() + a.timeout
        while "Bootstrapped 100%" not in read(f"{root}/client/log"):
            dead = [c.args[2] for c in children if c.poll() is not None]
            if dead or time.time() > deadline:
                sys.exit(f"network did not start; stopped: {dead}; see the log files in {root}")
            time.sleep(0.5)
        onion = read(f"{root}/client/onion/hostname").strip() if a.onion else None
        print(json.dumps({"socks": f"127.0.0.1:{a.port}", "onion": onion}), flush=True)
        while True:
            signal.pause()
    except KeyboardInterrupt:
        pass
    finally:
        for c in children:
            c.terminate()
        for c in children:
            c.wait()


def read(path):
    try:
        with open(path) as f:
            return f.read()
    except FileNotFoundError:
        return ""


if __name__ == "__main__":
    main()
