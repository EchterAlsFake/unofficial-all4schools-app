"""School portal addresses and the bundled, locally reviewed directory."""

import json
from pathlib import Path
import re
from urllib.parse import urlsplit

LEGACY_PORTAL = "https://edith-stein-schulstiftung.a4.school/"
_DNS_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
_URL_SCHEME = re.compile(r"[a-z][a-z0-9+.-]*://", re.IGNORECASE)


def normalize_portal(value: str) -> str:
    """Return the HTTPS root from a hostname or a copied portal sign-in URL."""
    value = value.strip()
    if not value or len(value) > 2048 or any(char.isspace() or not char.isprintable() or char == "\\" for char in value):
        raise ValueError("Invalid portal address")
    parsed = urlsplit(value if _URL_SCHEME.match(value) else f"https://{value}")
    if parsed.scheme != "https" or not parsed.hostname or "@" in parsed.netloc or parsed.netloc.endswith(":"):
        raise ValueError("Expected an HTTPS portal host")
    host = parsed.hostname.encode("idna").decode("ascii")
    labels = host.split(".")
    if (len(host) > 253 or len(labels) < 2 or not labels[-1][:1].isalpha()
            or not all(_DNS_LABEL.fullmatch(label) for label in labels)):
        raise ValueError("Expected a complete portal hostname")
    port = parsed.port
    if port == 0:
        raise ValueError("Invalid portal port")
    return f"https://{host}{f':{port}' if port not in (None, 443) else ''}/"


SCHOOLS = tuple(json.loads(Path(__file__).with_name("schools.json").read_text(encoding="utf-8")))
_SCHOOL_NAMES = {school["url"]: school["name"] for school in SCHOOLS}


def portal_host(portal: str) -> str:
    return urlsplit(portal).netloc


def school_name(portal: str) -> str:
    return _SCHOOL_NAMES.get(portal) or portal_host(portal)
