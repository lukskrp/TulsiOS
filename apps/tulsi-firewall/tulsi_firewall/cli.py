"""`tulsi-firewall`: the Firewall app's changes from a terminal, or by an agent (ADR 0048).

  tulsi-firewall status
  tulsi-firewall allow 8080[/tcp|/udp] [--name NAME] [--public | --everywhere]
  tulsi-firewall allow-app SERVICE [--public | --everywhere]   (kdeconnect, ssh, …)
  tulsi-firewall remove NAME|PORT|SERVICE
  tulsi-firewall profile CONNECTION home|public
  tulsi-firewall on | off
"""

from __future__ import annotations

import argparse
import re
import sys

from . import config, known, system
from tulsi_i18n import _


def parse_port(text: str) -> tuple[int, str]:
    m = re.fullmatch(r"(\d{1,5})(?:/(tcp|udp))?", text.strip().lower())
    if not m or not 1 <= int(m.group(1)) <= 65535:
        raise argparse.ArgumentTypeError(_("not a port: {text!r} (for example 8080 or 8080/udp)").format(text=text))
    return int(m.group(1)), m.group(2) or "tcp"


def _profiles(args) -> tuple[str, ...]:
    if args.everywhere:
        return ("home", "public")
    if args.public:
        return ("public",)
    return ("home",)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="tulsi-firewall", description=_("TulsiOS's firewall (ADR 0048)."))
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help=_("Is it on, what is open, which profile each network has."))
    for name, help_ in (("allow", _("Open a port.")), ("allow-app", _("Allow an app by firewalld service name."))):
        a = sub.add_parser(name, help=help_)
        a.add_argument("what", type=parse_port if name == "allow" else str)
        a.add_argument("--name", help=_("What it is for (shown in the app)."))
        where = a.add_mutually_exclusive_group()
        where.add_argument("--public", action="store_true", help=_("On public networks only."))
        where.add_argument("--everywhere", action="store_true", help=_("On home and public networks."))
    r = sub.add_parser("remove", help=_("Remove a rule by its name, port or service."))
    r.add_argument("what")
    pr = sub.add_parser("profile", help=_("Mark a network home or public."))
    pr.add_argument("connection")
    pr.add_argument("profile", choices=config.PROFILES)
    sub.add_parser("on", help=_("Turn the firewall on."))
    sub.add_parser("off", help=_("Turn the firewall off (not recommended)."))
    return p


def new_settings(args, current: config.Settings) -> config.Settings | None:
    """The settings after the command, or None when it doesn't change them."""
    if args.command == "allow":
        port, protocol = args.what
        rule = config.Rule(name=args.name or f"Port {port}", port=port, protocol=protocol,
                           profiles=_profiles(args))
        return config.add(current, rule)
    if args.command == "allow-app":
        app = known.by_service(args.what)
        rule = config.Rule(name=args.name or (app.name if app else args.what), service=args.what,
                           profiles=_profiles(args))
        return config.add(current, rule)
    if args.command == "remove":
        return config.remove(current, args.what)
    if args.command in ("on", "off"):
        return config.Settings(active=args.command == "on", rules=current.rules)
    return None


def status() -> str:
    note = ""
    try:
        settings = system.current_settings()
    except RuntimeError as e:
        # No configuration.nix to read (tulsid missing): show what firewalld has.
        settings = config.Settings(active=system.running())
        note = f" (can't read the saved settings: {e})"
    lines = [f"Firewall: {'on' if settings.active else 'off'}"
             + ("" if not settings.active or system.running() else " (firewalld is not running)") + note]
    lines.append("Networks:")
    for n in system.networks():
        profile = "not chosen yet (public)" if n.profile == "unset" else n.profile
        lines.append(f"  {n.name} ({n.device}): {profile}")
    lines.append("Opened by TulsiOS (home networks):")
    for port, reason in system.opened_by_tulsios(settings):
        lines.append(f"  {port}: {reason}")
    lines.append("Your rules:")
    for r in settings.rules or ():
        lines.append(f"  {r.name}: {r.what} ({', '.join(r.profiles)})")
    if not settings.rules:
        lines.append("  (none)")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "status":
        print(status())
        return 0
    if args.command == "profile":
        ok, out = system.set_profile(args.connection, args.profile)
        print(out, file=sys.stdout if ok else sys.stderr)
        return 0 if ok else 1
    current = system.current_settings()
    new = new_settings(args, current)
    if new == current:
        print(_("Nothing to change."))
        return 0
    ok, out = system.apply(new)
    if out:
        print(out, file=sys.stdout if ok else sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
