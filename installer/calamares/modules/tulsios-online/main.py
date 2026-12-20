#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#
# Runs first, before anything is written to the disk (ADR 0020, 0032, 0047). The ISO
# installs Ocimum Desktop, Hyprland, dwm and SonicDE from itself, and carries the
# extra software ticked on the installer's last page; only COSMIC DE and KDE
# Plasma 6 are downloaded from the TulsiOS cache during the installation. Without
# a connection to that cache, stop here with a clear message, rather than after
# partitioning or by compiling for hours.
#
# ADR 0047: when the ISO carries the extras' closure manifests (one <id>.txt per
# extra, every store path; nix/lib/extras-closures.nix), each ticked extra is also
# checked path by path against the TulsiOS cache and cache.nixos.org. One missing
# from both would be compiled during the installation, for hours: stop and name it.
# Without manifests (a plain package build), the ping alone decides, as before.

import concurrent.futures
import gettext
import os
import pathlib
import urllib.error
import urllib.request

import libcalamares

_ = gettext.translation(
    "calamares-python",
    localedir=libcalamares.utils.gettext_path(),
    languages=libcalamares.utils.gettext_languages(),
    fallback=True,
).gettext

# What the ISO does not carry: it comes from the cache. SonicDE, dwm and the
# extras are baked into the ISO, so their store paths are found on it.
ONLINE_DESKTOPS = {
    "cosmic": "COSMIC DE",
    "kde": "KDE Plasma 6",
}
ONLINE_EXTRAS = {
    "libreoffice": "LibreOffice",
    "bottles": "Bottles",
    "lutris": "Lutris",
    "vlc": "VLC",
    "lunduke-video": "Lunduke Video",
    "msfonts": "Microsoft fonts",
    "xournal": "Xournal++",
    "gimp": "GIMP",
    "solitaire": "Solitaire",
}
# "GTK only" on the Toolkit page (ADR 0065, 0067) leaves out the Qt extras on
# Ocimum Desktop and dwm, as tulsi_installer.render.toolkit_extras does (keep in
# step). SonicDE uses both toolkits: there it changes nothing.
NOT_GTK_EXTRAS = ("vlc", "lutris")

DEFAULT_URL = "https://cache.skarptech.org/tulsi/nix-cache-info"
UPSTREAM = "https://cache.nixos.org"
# Parallel narinfo lookups: a closure is a few hundred to a thousand paths.
WORKERS = 16


def ticked_extras():
    """The ids of the ticked extras that need the cache, in page order."""
    ticked = libcalamares.globalstorage.value("packagechooser_extras") or []
    if isinstance(ticked, str):
        ticked = ticked.split(",")
    wanted = [t.strip() for t in ticked if t and t.strip()]
    if libcalamares.globalstorage.value("packagechooser_toolkit") == "one":
        desktop = libcalamares.globalstorage.value("packagechooser_packagechooser") or "ocimum"
        if desktop not in ("sonic", "kde"):
            if "vlc" in wanted:
                wanted.append("lunduke-video")
            wanted = [e for e in wanted if e not in NOT_GTK_EXTRAS]
    return [e for e in ONLINE_EXTRAS if e in wanted]


def online_choices():
    """The names of the chosen things that need the cache."""
    desktop = libcalamares.globalstorage.value("packagechooser_packagechooser") or "ocimum"
    names = [ONLINE_DESKTOPS[desktop]] if desktop in ONLINE_DESKTOPS else []
    return names + [ONLINE_EXTRAS[e] for e in ticked_extras() if not extra_in_store(e)]


def pretty_name():
    return _("Checking the connection to the TulsiOS package cache.")


def reachable(url, timeout=15):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as reply:
            return 200 <= reply.status < 400
    except (urllib.error.URLError, OSError, ValueError):
        return False


def closures_dir():
    """Where the extras' manifests are: TULSIOS_EXTRA_CLOSURES, or next to this
    module in the Calamares extensions ($out/share/tulsios/extra-closures, this file
    being $out/lib/calamares/modules/tulsios-online/main.py). None without them."""
    env = os.environ.get("TULSIOS_EXTRA_CLOSURES")
    if env:
        path = pathlib.Path(env)
        return path if path.is_dir() else None
    here = pathlib.Path(__file__).resolve()
    if len(here.parents) < 5:
        return None
    path = here.parents[4] / "share" / "tulsios" / "extra-closures"
    return path if path.is_dir() else None


def manifest(directory, extra):
    """The store paths of the extra's closure, or None when it has no manifest."""
    try:
        text = (directory / "{}.txt".format(extra)).read_text()
    except OSError:
        return None
    return [line.strip() for line in text.splitlines() if line.strip().startswith("/nix/store/")]


def extra_in_store(extra):
    """True when the extra's whole closure is already on this ISO."""
    directory = closures_dir()
    if directory is None:
        return False
    paths = manifest(directory, extra)
    return bool(paths) and all(os.path.exists(path) for path in paths)


def cache_base(url):
    """https://host/tulsi/nix-cache-info -> https://host/tulsi"""
    return url[: -len("/nix-cache-info")] if url.endswith("/nix-cache-info") else url.rstrip("/")


def narinfo_present(base, store_path, timeout=15):
    digest = store_path.rsplit("/", 1)[-1].split("-", 1)[0]
    try:
        with urllib.request.urlopen("{}/{}.narinfo".format(base, digest), timeout=timeout) as reply:
            return 200 <= reply.status < 300
    except (urllib.error.URLError, OSError, ValueError):
        return False


def first_missing(paths, caches):
    """The first store path that neither this ISO nor a cache has, or None."""
    def missing(path):
        # The ISO carries the extras, so its own store answers first.
        if os.path.exists(path):
            return None
        return None if any(narinfo_present(base, path) for base in caches) else path

    with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for result in pool.map(missing, paths):
            if result is not None:
                return result
    return None


def check_extras(url):
    """(extra id, missing store path) for the first ticked extra the caches lack, or None."""
    directory = closures_dir()
    if directory is None:
        return None
    caches = [cache_base(url), libcalamares.job.configuration.get("upstream", UPSTREAM)]
    for extra in ticked_extras():
        paths = manifest(directory, extra)
        if not paths:
            continue
        lost = first_missing(paths, caches)
        if lost is not None:
            return extra, lost
        libcalamares.utils.debug("tulsios-online: {} is in the cache ({} paths)".format(extra, len(paths)))
    return None


def run():
    names = online_choices()
    if not names:
        return None
    name = _(" and ").join(names)
    url = libcalamares.job.configuration.get("url", DEFAULT_URL)
    if not reachable(url):
        return (
            _("{} needs an internet connection").format(name),
            _("{} is downloaded from the TulsiOS package cache during the installation, and "
              "the cache cannot be reached ({}). Nothing has been written to the disk. Connect "
              "to the internet and start the installation again, or go back and choose a desktop "
              "and software that install from this USB stick.").format(name, url),
        )
    libcalamares.utils.debug("tulsios-online: {} answers".format(url))
    lacking = check_extras(url)
    if lacking is None:
        return None
    extra, path = lacking
    extra_name = ONLINE_EXTRAS[extra]
    return (
        _("{} is not in the package cache yet").format(extra_name),
        _("Installing {} now would mean building it on this computer, which can take hours: "
          "the TulsiOS package cache doesn't have all of it yet (missing: {}). Nothing has "
          "been written to the disk. Go back and untick {} to install without it, and add "
          "it later from the Software Center, or try again later.").format(extra_name, path, extra_name),
    )
