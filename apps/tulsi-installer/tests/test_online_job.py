"""The Calamares job `tulsios-online` (ADR 0020): SonicDE installs from the TulsiOS
cache, so without it the job stops before anything is written to the disk."""

import http.server
import importlib.util
import pathlib
import sys
import threading
import types

import pytest

JOB = pathlib.Path(__file__).resolve().parents[3] / "installer/calamares/modules/tulsios-online/main.py"
pytestmark = pytest.mark.skipif(not JOB.exists(), reason="needs the TulsiOS source tree")


def load_job(desktop, url, extras=""):
    calamares = types.ModuleType("libcalamares")
    answers = {"packagechooser_packagechooser": desktop, "packagechooser_extras": extras}
    calamares.globalstorage = types.SimpleNamespace(value=answers.get)
    calamares.job = types.SimpleNamespace(configuration={"url": url})
    calamares.utils = types.SimpleNamespace(
        gettext_path=lambda: None, gettext_languages=lambda: ["en"], debug=lambda message: None
    )
    sys.modules["libcalamares"] = calamares
    spec = importlib.util.spec_from_file_location("tulsios_online", JOB)
    job = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(job)
    return job


@pytest.fixture
def cache():
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"StoreDir: /nix/store\n")

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/nix-cache-info"
    server.shutdown()


# A port nothing listens on: the connection is refused at once.
UNREACHABLE = "http://127.0.0.1:9/nix-cache-info"


def test_sonic_with_the_cache_goes_on(cache):
    assert load_job("sonic", cache).run() is None


def test_sonic_without_the_cache_stops_before_the_disk():
    title, message = load_job("sonic", UNREACHABLE).run()
    assert "SonicDE" in title and "internet" in title
    assert "Nothing has been written to the disk" in message
    assert UNREACHABLE in message


@pytest.mark.parametrize("desktop", ["ocimum", "hyprland", None])
def test_desktops_on_the_iso_need_no_cache(desktop):
    assert load_job(desktop, UNREACHABLE).run() is None


def test_ocimum_alone_needs_no_connection():
    assert load_job("ocimum", UNREACHABLE).run() is None


def test_libreoffice_needs_the_cache(cache):
    assert load_job("ocimum", cache, extras="libreoffice").run() is None
    title, message = load_job("hyprland", UNREACHABLE, extras="libreoffice").run()
    assert "LibreOffice" in title and "internet" in title
    assert "Nothing has been written to the disk" in message


def test_microsoft_fonts_need_the_cache():
    title, _message = load_job("ocimum", UNREACHABLE, extras="msfonts").run()
    assert "Microsoft fonts" in title


def test_bottles_and_lutris_need_the_cache_too():
    title, _message = load_job("ocimum", UNREACHABLE, extras="bottles,lutris").run()
    assert "Bottles" in title and "Lutris" in title


def test_gimp_needs_the_cache_too(cache):
    assert load_job("ocimum", cache, extras="gimp").run() is None
    title, message = load_job("ocimum", UNREACHABLE, extras="gimp").run()
    assert "GIMP" in title and "internet" in title
    assert "Nothing has been written to the disk" in message


def test_sonic_and_libreoffice_are_named_together():
    title, _message = load_job("sonic", UNREACHABLE, extras=["libreoffice"]).run()
    assert "SonicDE" in title and "LibreOffice" in title


def narinfo_handler(served):
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/nix-cache-info":
                body = b"StoreDir: /nix/store\n"
            elif self.path.endswith(".narinfo") and self.path[1:-8] in served:
                body = "FileSize: 1\nNarSize: 2\n".encode()
            else:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    return Handler


@pytest.fixture
def narinfo_cache(tmp_path):
    served = set()
    server = http.server.HTTPServer(("127.0.0.1", 0), narinfo_handler(served))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/nix-cache-info", served, tmp_path
    server.shutdown()


def manifest(tmp_path, extra, *paths):
    (tmp_path / "{}.txt".format(extra)).write_text("\n".join(paths) + "\n")
    return str(tmp_path)


def run_with_closures(desktop, url, extras, closures):
    import os

    os.environ["TULSIOS_EXTRA_CLOSURES"] = closures
    try:
        return load_job(desktop, url, extras=extras).run()
    finally:
        os.environ.pop("TULSIOS_EXTRA_CLOSURES", None)


def test_ticked_extra_present_in_cache_passes(narinfo_cache):
    url, served, tmp_path = narinfo_cache
    served.update({"abc123", "def456"})
    closures = manifest(tmp_path, "xournal",
                         "/nix/store/abc123-xournalpp-1.3.8",
                         "/nix/store/def456-lib-1.0")
    assert run_with_closures("ocimum", url, "xournal", closures) is None


def test_ticked_extra_missing_from_cache_names_it(narinfo_cache):
    url, _served, tmp_path = narinfo_cache
    closures = manifest(tmp_path, "gimp", "/nix/store/aaa111-gimp-3.2.8")
    title, message = run_with_closures("ocimum", url, "gimp", closures)
    assert "GIMP" in title and "not in the package cache yet" in title
    assert "aaa111" in message and "Nothing has been written" in message


def test_without_manifests_only_the_cache_is_checked(narinfo_cache):
    url, _served, _tmp = narinfo_cache
    # No TULSIOS_EXTRA_CLOSURES: the ticked extra passes on the ping alone.
    assert load_job("ocimum", url, extras="gimp").run() is None


@pytest.mark.parametrize("desktop,label", [
    ("cosmic", "COSMIC DE"),
    ("kde", "KDE Plasma 6"),
    ("sonic", "SonicDE (X11)"),
    ("dwm", "dwm (X11)"),
])
def test_all_online_desktops_need_cache(cache, desktop, label):
    assert load_job(desktop, cache).run() is None
    title, message = load_job(desktop, UNREACHABLE).run()
    assert label in title and "internet" in title
    assert "Nothing has been written to the disk" in message
