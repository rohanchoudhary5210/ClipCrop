"""Launch the dashboard for a local workspace."""

from __future__ import annotations

import argparse
from pathlib import Path

from creatoros.dashboard.tls import initialize_tls, tls_paths
from creatoros.errors import CreatorOSError
from creatoros.storage import StorageEngine, find_workspace_root


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, help="Workspace root containing config.json and data/")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init-tls", help="Create a loopback certificate and a public CA for manual trust")
    serve = commands.add_parser("serve", help="Serve the compiled UI and API over loopback HTTPS")
    serve.add_argument("--owner-key", type=Path, help="Enrolled encrypted private key outside the workspace")
    serve.add_argument("--port", type=int, help="Override dashboard.api_port from the workspace configuration")
    serve.add_argument("--cert", type=Path, help="Trusted loopback TLS certificate or certificate/key bundle")
    serve.add_argument("--tls-key", type=Path, help="Private key if separate from --cert")
    serve.add_argument("--web-dist", type=Path, help="Compiled UI directory if outside dashboard/web/dist")
    args = parser.parse_args()
    try:
        root = find_workspace_root(args.workspace)
        if args.command == "init-tls":
            result = initialize_tls(root)
            print(f"Public dashboard CA: {result['ca']}")
            print(f"CA SHA-256 fingerprint: {result['ca_der_sha256']}")
            print("See dashboard/README.md to review and trust the CA before use.")
            return
        try:
            import uvicorn

            from creatoros.dashboard.app import create_app
        except ModuleNotFoundError:
            parser.exit(2, "Install the dashboard dependencies with python -m pip install -e '.[api]'.\n")
        if args.tls_key and not args.cert:
            parser.error("--tls-key requires --cert.")
        cert = args.cert or tls_paths(root)[1]
        if not cert.is_file() or (args.tls_key and not args.tls_key.is_file()):
            parser.error("Provide an existing TLS certificate or run init-tls.")
        config = StorageEngine(root).load_config().get("dashboard", {})
        port = args.port if args.port is not None else config.get("api_port", 8420)
        if type(port) is not int or not 1024 <= port <= 65535:
            parser.error("Provide a dashboard port from 1024 to 65535.")
        app = create_app(
            root, origin=f"https://127.0.0.1:{port}", owner_key=args.owner_key, assets_dir=args.web_dist,
        )
        uvicorn.run(
            app, host="127.0.0.1", port=port, ssl_certfile=cert, ssl_keyfile=args.tls_key,
            proxy_headers=False, workers=1, access_log=False, server_header=False,
        )
    except (CreatorOSError, OSError, ValueError) as exc:
        parser.exit(2, f"ClipCrop dashboard: {exc}\n")


if __name__ == "__main__":
    main()
