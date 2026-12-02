"""Generate a local-only HTTPS certificate without changing OS trust."""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from ipaddress import IPv4Address
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from creatoros.errors import ValidationError
from creatoros.storage import atomic_write_bytes, safe_resolve

TLS_DIRECTORY = "logs/.dashboard-tls"


def tls_paths(root: Path) -> tuple[Path, Path]:
    public, server = (safe_resolve(root, f"{TLS_DIRECTORY}/{name}") for name in ("ca.pem", "server.pem"))
    if public != root / TLS_DIRECTORY / "ca.pem" or server != root / TLS_DIRECTORY / "server.pem":
        raise ValidationError("The dashboard TLS files must use their canonical workspace paths.")
    return public, server


def initialize_tls(root: Path) -> dict[str, str]:
    public, server = tls_paths(root)
    if public.exists() or server.exists():
        raise ValidationError("Dashboard TLS files already exist. Use the existing pair or supply a trusted certificate.")
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    leaf_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = datetime.now(timezone.utc)
    start, end = now - timedelta(minutes=10), now + timedelta(days=365)
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "ClipCrop Local Dashboard CA")])
    leaf_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])
    ca = (
        x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name).public_key(ca_key.public_key())
        .serial_number(x509.random_serial_number()).not_valid_before(start).not_valid_after(end)
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), critical=False)
        .add_extension(x509.KeyUsage(False, False, False, False, False, True, True, False, False), critical=True)
        .sign(ca_key, hashes.SHA256())
    )
    leaf = (
        x509.CertificateBuilder().subject_name(leaf_name).issuer_name(ca_name).public_key(leaf_key.public_key())
        .serial_number(x509.random_serial_number()).not_valid_before(start).not_valid_after(end)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.SubjectAlternativeName([x509.IPAddress(IPv4Address("127.0.0.1"))]), critical=False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .sign(ca_key, hashes.SHA256())
    )
    public_bytes = ca.public_bytes(serialization.Encoding.PEM)
    bundle = leaf.public_bytes(serialization.Encoding.PEM) + leaf_key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption(),
    )
    atomic_write_bytes(server, bundle, overwrite=False)
    atomic_write_bytes(public, public_bytes, overwrite=False)
    return {
        "ca": str(public), "server": str(server),
        "ca_der_sha256": hashlib.sha256(ca.public_bytes(serialization.Encoding.DER)).hexdigest(),
    }
