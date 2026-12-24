"""Downloads Debian packages of fixed versions, checks them, and unpacks them into a folder that the
sandbox uses as root. Used by build.py; the packages wanted stand in shelf.txt and shelf-python.txt."""
import gzip, hashlib, io, lzma, os, re, shutil, subprocess, tarfile, urllib.request

MIRROR = "http://deb.debian.org/debian/"


def packages(index):
    found = {}
    for block in lzma.open(index, "rt").read().split("\n\n"):
        fields = dict(re.findall(r"^([A-Za-z0-9-]+): (.*)$", block, re.M))
        if "Package" in fields:
            found[fields["Package"]] = fields
    return found


def ranking(path):
    order = []
    for line in gzip.open(path, "rt", errors="replace"):
        parts = line.split()
        if parts and parts[0].isdigit():
            order.append(parts[1])
    return order


def closure(names, index, skip=()):
    provides = {}
    for name, fields in index.items():
        for item in fields.get("Provides", "").split(","):
            if item.strip():
                provides.setdefault(item.split("(")[0].strip().split(":")[0], name)
    todo, done = list(names), []
    while todo:
        name = todo.pop(0)
        name = name if name in index else provides.get(name)
        if not name or name in done or name in skip:
            continue
        done.append(name)
        for field in ("Pre-Depends", "Depends"):
            for item in index[name].get(field, "").split(","):
                first = item.split("|")[0].split("(")[0].strip().split(":")[0]
                if first:
                    todo.append(first)
    return done


def download(fields, folder):
    path = os.path.join(folder, os.path.basename(fields["Filename"]))
    if not os.path.exists(path):
        data = urllib.request.urlopen(MIRROR + fields["Filename"], timeout=120).read()
        if hashlib.sha256(data).hexdigest() != fields["SHA256"]:
            raise SystemExit("wrong hash: " + path)
        with open(path + ".part", "wb") as out:
            out.write(data)
        os.rename(path + ".part", path)
    return path


PAGE = re.compile(r"usr/share/man/man[16]/([^/]+)\.[16][a-z]*\.gz")


def manuals(debs):
    """{name of a page: (package, source)}, without pages that only point to another."""
    found = {}
    for package, path in debs.items():
        raw = subprocess.run(["dpkg-deb", "--fsys-tarfile", path], capture_output=True, check=True)
        for item in tarfile.open(fileobj=io.BytesIO(raw.stdout)):
            page = PAGE.fullmatch(os.path.normpath(item.name))
            if page and item.isfile():
                source = gzip.decompress(tar_read(raw.stdout, item))
                if not source.lstrip().startswith(b".so "):
                    found[re.sub(r"^x86_64-linux-gnu-|-im7\.q16$", "", page[1])] = (package, source)
    return found


LEFT_OUT = re.compile(r"usr/share/(doc|man|info|locale|icons|lintian|bash-completion|zsh|fish|bug|menu|"
                      r"applications|mime|glib-2.0|pixmaps|gitweb|libthai|poppler|fonts/X11)/|"
                      r"(var|run|boot|dev|proc|sys|tmp|home|root|srv|mnt|media|opt)/|"
                      r"usr/lib/(systemd|udev|tmpfiles.d|sysusers.d)/|etc/(systemd|init.d|cron)")


def unpack(debs, root):
    """Writes the files of the packages. The project drive has no links, so a link becomes a copy."""
    links = {}
    for path in debs.values():
        raw = subprocess.run(["dpkg-deb", "--fsys-tarfile", path], capture_output=True, check=True)
        for item in tarfile.open(fileobj=io.BytesIO(raw.stdout)):
            name = os.path.normpath(item.name)
            name = re.sub(r"^(bin|lib|lib64|sbin)/", r"usr/\1/", name)
            if LEFT_OUT.match(name) or item.isdir():
                continue
            if name in ("bin", "lib", "lib64", "sbin"):
                continue                                       # the sandbox makes these links itself
            if item.issym() or item.islnk():
                target = item.linkname if item.islnk() else os.path.join("/" + os.path.dirname(name), item.linkname)
                target = re.sub(r"^(bin|lib|lib64|sbin)/", r"usr/\1/", os.path.normpath(target).lstrip("/."))
                links[name] = target
            elif item.isfile():
                put(os.path.join(root, name), tar_read(raw.stdout, item))
    for name in links:
        target, steps = name, 0
        while target in links and steps < 20:
            target, steps = links[target], steps + 1
        source = os.path.join(root, target)
        if name.startswith("usr/lib/git-core/") and target.endswith("/git"):
            continue                                       # built into git itself, 130 copies of it
        if os.path.isfile(source):
            put(os.path.join(root, name), open(source, "rb").read())
        elif os.path.isdir(source) and not os.path.exists(os.path.join(root, name)):
            shutil.copytree(source, os.path.join(root, name))


def finish(root):
    """What the install scripts of the packages would have done, as far as scenes need it."""
    for name, target in (("awk", "mawk"), ("c++", "g++"), ("cc", "gcc")):
        shutil.copyfile(f"{root}/usr/bin/{target}", f"{root}/usr/bin/{name}")
    libraries = root + "/usr/lib/x86_64-linux-gnu"
    for name in ("blas/libblas.so.3", "lapack/liblapack.so.3"):
        if os.path.exists(f"{libraries}/{name}"):
            shutil.copyfile(f"{libraries}/{name}", f"{libraries}/{os.path.basename(name)}")
    for name in os.listdir(root + "/usr/bin"):
        if name.endswith("-im7.q16"):
            shutil.copyfile(f"{root}/usr/bin/{name}", f"{root}/usr/bin/{name[:-8]}")
    subprocess.run(["bwrap", "--unshare-all", "--bind", root + "/usr", "/usr", "--symlink", "usr/lib", "/lib",
                    "--symlink", "usr/lib64", "/lib64", "/usr/bin/dot", "-c"], check=True)
    subprocess.run(["bwrap", "--unshare-all", "--bind", root + "/usr", "/usr", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
                    "/usr/bin/python3", "-m", "compileall", "-q", "--invalidation-mode", "unchecked-hash",
                    "/usr/lib/python3.13", "/usr/lib/python3"], check=False)
    put(f"{root}/etc/passwd", b"root:x:0:0:root:/root:/bin/bash\nyou:x:1000:1000:You:/home/you:/bin/bash\n")
    put(f"{root}/etc/group", b"root:x:0:\nyou:x:1000:\n")


def tar_read(raw, item):
    return raw[item.offset_data:item.offset_data + item.size]


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as out:
        out.write(data)
