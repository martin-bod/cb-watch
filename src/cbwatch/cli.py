"""Ligne de commande : ``python -m cbwatch run`` et ``python -m cbwatch serve``."""

import argparse
import functools
import http.server
import os
import socket
from datetime import date
from pathlib import Path

from cbwatch.config import DEFAULT_CONFIG, PROJECT, load_config

SITE = PROJECT / "site"
DEFAULT_OUT = SITE / "data" / "brief.json"
DEFAULT_STATE = PROJECT / "state" / "state.json"


def lan_ip() -> str:
    """Adresse du Mac sur le réseau local (pour ouvrir l'app depuis l'iPhone)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))  # aucune donnée envoyée : sert à choisir l'interface
        return str(s.getsockname()[0])
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def cmd_run(args: argparse.Namespace) -> int:
    from cbwatch.brief import build, write

    cfg = load_config(args.config)
    today = date.fromisoformat(args.date) if args.date else date.today()
    brief = build(
        cfg,
        today,
        args.state,
        send_notifications=not args.no_notify,
        digest=args.digest,
    )
    write(brief, args.out)
    n_new = sum(a["new"] for a in brief["alerts"])
    print(
        f"brief écrit : {args.out}\n"
        f"  {len(brief['markets'])} marchés, {len(brief['bonds'])} CB, "
        f"{len(brief['alerts'])} alertes ({n_new} nouvelles), "
        f"{len(brief['deals'])} opérations CB (SEC : {brief['edgar']}), "
        f"{len(brief['quotes'])} cours, {len(brief['headlines'])} titres macro, "
        f"{brief['notified']} notification(s)"
    )
    for err in brief["errors"]:
        print(f"  ! {err}")
    if not os.environ.get("NTFY_TOPIC") and not args.no_notify:
        print("  (NTFY_TOPIC absent : aucune notification envoyée)")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(SITE))
    server = http.server.ThreadingHTTPServer(("0.0.0.0", args.port), handler)
    print(
        f"cb-watch servi sur http://localhost:{args.port}\n"
        f"Depuis l'iPhone (même Wi-Fi) : http://{lan_ip()}:{args.port}\n"
        "Ctrl+C pour arrêter."
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cbwatch", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="construire le brief et notifier les nouveautés")
    run.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    run.add_argument("--out", type=Path, default=DEFAULT_OUT)
    run.add_argument("--state", type=Path, default=DEFAULT_STATE)
    run.add_argument("--date", help="date de valorisation AAAA-MM-JJ (défaut : aujourd'hui)")
    run.add_argument("--no-notify", action="store_true", help="ne rien envoyer sur ntfy")
    run.add_argument("--digest", action="store_true", help="envoyer aussi le résumé du jour")
    run.set_defaults(func=cmd_run)
    serve = sub.add_parser("serve", help="servir l'app sur le réseau local")
    serve.add_argument("--port", type=int, default=8000)
    serve.set_defaults(func=cmd_serve)
    args = parser.parse_args(argv)
    code: int = args.func(args)
    return code
