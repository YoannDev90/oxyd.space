#!/usr/bin/env python3
"""Sync every managed zone from config/domains.json with deSEC.

Tokens live in a sops-encrypted config/secrets.enc.json (one key per zone,
see config/secrets.example.json). GitHub only stores the single age private
key as the SOPS_AGE_KEY secret.
"""

import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from urllib.parse import urlparse

DESEC_API = "https://desec.io/api/v1"
MANAGED_TAG = "oxyd-auto"
DOMAINS_DIR = "domains"
CONFIG_FILE = os.path.join("config", "domains.json")
SECRETS_FILE = os.path.join("config", "secrets.enc.json")
DEFAULT_TTL = 3600
REDIRECT_TTL = 900
REDIRECT_CENTER = "redirect.center"
MAX_RETRIES = 4
TIMEOUT = 30
ALLOWED_TYPES = ("CNAME", "A", "AAAA", "TXT")


def load_zone_registry():
    try:
        with open(CONFIG_FILE, encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        raise RuntimeError(f"{CONFIG_FILE} not found")
    except json.JSONDecodeError as e:
        raise RuntimeError(f"{CONFIG_FILE} is not valid JSON: {e}")
    zones = [
        z for z in (data.get("zones") or []) if isinstance(z, dict) and z.get("domain")
    ]
    if not zones:
        raise RuntimeError(f"no zones defined in {CONFIG_FILE}")
    for z in zones:
        if not isinstance(z.get("token_key"), str) or not z["token_key"]:
            raise RuntimeError(
                f"zone {z['domain']}: missing 'token_key' entry in {CONFIG_FILE}"
            )
    return zones


def decrypt_secrets():
    try:
        proc = subprocess.run(
            ["sops", "-d", SECRETS_FILE], capture_output=True, text=True
        )
    except FileNotFoundError:
        raise RuntimeError(
            f"could not decrypt {SECRETS_FILE}: sops is not installed. "
            "Install sops and set SOPS_AGE_KEY, or use OXYD_DRY_RUN=true."
        )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        hint = f" ({detail[-1]})" if detail else ""
        raise RuntimeError(
            f"could not decrypt {SECRETS_FILE}{hint}. Is sops installed and SOPS_AGE_KEY set?"
        )
    return json.loads(proc.stdout)


def token_for(zone_cfg, secrets):
    key = zone_cfg["token_key"]
    token = (secrets or {}).get(key)
    if not token:
        raise RuntimeError(
            f"zone {zone_cfg['domain']}: secret '{key}' not found in {SECRETS_FILE} "
            "(add it with `sops " + SECRETS_FILE + "`)"
        )
    return token


def api(method, path, body=None, token=None):
    data = None
    headers = {
        "Authorization": f"Token {token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if body is not None:
        data = json.dumps(body).encode()
    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        req = urllib.request.Request(
            f"{DESEC_API}{path}", data=data, method=method, headers=headers
        )
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as res:
                raw = res.read().decode()
                return res.status, json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            raw = e.read().decode()
            if e.code == 429 or e.code >= 500:
                delay = min(2 ** (attempt - 1), 8)
                print(f"deSEC API HTTP {e.code}, retrying in {delay}s…")
                time.sleep(delay)
                last_error = f"HTTP {e.code}"
                continue
            raise RuntimeError(
                f"deSEC API {method} {path} failed: HTTP {e.code} {raw[:200]}"
            )
        except urllib.error.URLError as e:
            delay = min(2 ** (attempt - 1), 8)
            print(f"network error ({e.reason}), retrying in {delay}s…")
            time.sleep(delay)
            last_error = str(e.reason)
    raise RuntimeError(
        f"deSEC API {method} {path} failed after {MAX_RETRIES} attempts ({last_error})"
    )


def pres_content(rtype, value):
    value = str(value).strip()
    if rtype == "CNAME":
        return value.rstrip(".").lower() + "."
    if rtype == "TXT":
        text = value.strip().strip('"')
        chunks = [text[i : i + 255] for i in range(0, len(text), 255)]
        return " ".join(f'"{c}"' for c in chunks)
    return value.lower()


def _b32(value):
    import base64 as b64

    return b64.b32encode(value.encode()).decode().rstrip("=").lower()


_DNS_LABEL = re.compile(r"(?!-)[a-z0-9-]{1,63}(?<!-)")


def _is_plain_path(path):
    return all(_DNS_LABEL.fullmatch(part) for part in path.split("/"))


def build_redirect_cname(destination, status_code="301"):
    """Build a redirect.center CNAME value from a destination URL."""
    status_code = str(status_code)
    parsed = urlparse(destination)
    host = parsed.hostname or ""
    if not host:
        raise ValueError("destination has no hostname")
    if len(host) > 253 or not all(
        _DNS_LABEL.fullmatch(part) for part in host.split(".")
    ):
        raise ValueError("destination hostname is not a valid DNS name")
    port = parsed.port
    path = parsed.path or "/"
    scheme = parsed.scheme or "https"
    query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)

    parts = [host]
    if path != "/":
        raw_path = path.lstrip("/")
        if _is_plain_path(raw_path):
            for segment in raw_path.split("/"):
                parts.extend(("opts-slash", segment))
            parts.append("opts-slash")
        else:
            label = f"opts-path-{_b32(raw_path)}"
            if len(label) > 63:
                raise ValueError(
                    "destination path is too long for a redirect.center label"
                )
            parts.append(label)
    if query:
        query_str = urllib.parse.urlencode(query, doseq=True)
        label = f"opts-query-{_b32(query_str)}"
        if len(label) > 63:
            raise ValueError(
                "destination query is too long for a redirect.center label"
            )
        parts.append(label)
    if scheme == "https":
        parts.append("opts-https")
    if status_code in ("302", "307", "308"):
        parts.append(f"opts-statuscode-{status_code}")
    if port and port not in (80, 443):
        parts.append(f"opts-port-{port}")
    parts.append(REDIRECT_CENTER)
    cname = ".".join(parts) + "."
    if len(cname) > 253:
        raise ValueError("redirect CNAME is longer than 253 characters")
    return cname


def normalize_subname(value, zone):
    value = str(value).rstrip(".")
    suffix = f".{zone}"
    if value.lower().endswith(suffix.lower()):
        value = value[: -len(suffix)]
    return value.lower()


def load_configs(zone):
    zdir = os.path.join(DOMAINS_DIR, zone)
    configs = []
    if not os.path.isdir(zdir):
        return configs
    for fname in sorted(os.listdir(zdir)):
        if not fname.endswith(".json") or fname.startswith(("_", ".")):
            continue
        label = fname[:-5]
        with open(os.path.join(zdir, fname), encoding="utf-8") as fh:
            try:
                cfg = json.load(fh)
            except json.JSONDecodeError as e:
                raise RuntimeError(
                    f"{DOMAINS_DIR}/{zone}/{fname} is not valid JSON: {e}"
                )
        configs.append((label, cfg))
    return configs


def desired_records(configs):
    desired = {}

    def add(entry):
        key = (entry["subname"], entry["type"])
        for name, other_type in desired:
            if name == entry["subname"] and other_type != entry["type"]:
                if entry["type"] == "CNAME" or other_type == "CNAME":
                    raise RuntimeError(
                        f"{entry['subname']}: CNAME cannot coexist with {other_type}"
                    )
        current = desired.get(key)
        if current is None:
            desired[key] = entry
            return
        if current["comment"] != entry["comment"]:
            raise RuntimeError(
                f"{entry['subname']}: conflicting owners "
                f"({current['comment']} vs {entry['comment']})"
            )
        if current["ttl"] != entry["ttl"]:
            raise RuntimeError(f"{entry['subname']}: conflicting TTLs")
        if current["type"] == "CNAME" and current["records"] != entry["records"]:
            raise RuntimeError(f"{entry['subname']}: multiple CNAME values")
        for content in entry["records"]:
            if content not in current["records"]:
                current["records"].append(content)

    for label, cfg in configs:
        if not isinstance(cfg, dict):
            raise RuntimeError(f"{label}: configuration must be an object")
        owner = cfg.get("owner") or {}
        if not isinstance(owner, dict):
            raise RuntimeError(f"{label}: owner must be an object")
        tag = MANAGED_TAG + (
            f" owner=@{owner['github']}" if isinstance(owner.get("github"), str) else ""
        )

        redirect_to = cfg.get("redirect_to")
        if redirect_to:
            status_code = cfg.get("redirect_status", "301")
            try:
                cname_value = build_redirect_cname(redirect_to, status_code)
            except (TypeError, ValueError) as e:
                raise RuntimeError(f"{label}: {e}")
            add(
                {
                    "subname": label.lower(),
                    "type": "CNAME",
                    "ttl": REDIRECT_TTL,
                    "records": [cname_value],
                    "comment": tag[:255],
                }
            )
            continue

        names = [label]
        if cfg.get("www") is True:
            names.append(f"www.{label}")
        raw_records = cfg.get("records") or []
        if not isinstance(raw_records, list):
            raise RuntimeError(f"{label}: records must be an array")
        for name in names:
            subname = name.lower()
            for rec in raw_records:
                if not isinstance(rec, dict):
                    raise RuntimeError(f"{label}: each record must be an object")
                rtype = rec.get("type")
                if rtype not in ALLOWED_TYPES:
                    raise RuntimeError(f"{label}: unsupported record type {rtype!r}")
                add(
                    {
                        "subname": subname,
                        "type": rtype,
                        "ttl": rec["ttl"]
                        if isinstance(rec.get("ttl"), int)
                        else DEFAULT_TTL,
                        "records": [pres_content(rtype, rec.get("value"))],
                        "comment": tag[:255],
                    }
                )
    for entry in desired.values():
        entry["records"].sort()
    return desired


def fetch_all_rrsets(zone, token):
    rrsets = []
    path = f"/domains/{zone}/rrsets/"
    while path:
        _, batch = None, None
        req = urllib.request.Request(
            f"{DESEC_API}{path}",
            headers={"Authorization": f"Token {token}", "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as res:
                batch = json.loads(res.read().decode())
                link = res.headers.get("Link", "")
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"deSEC API GET {path} failed: HTTP {e.code}")
        rrsets.extend(batch)
        path = None
        match = re.search(r'<([^>]+)>;\s*rel="next"', link or "")
        if match:
            path = match.group(1).replace(DESEC_API, "")
    return rrsets


def diff(existing, desired, zone):
    managed = [
        r
        for r in existing
        if isinstance(r.get("comment"), str)
        and r["comment"].startswith(MANAGED_TAG)
        and r.get("type") in ALLOWED_TYPES
        and normalize_subname(r.get("subname", ""), zone) != ""
    ]
    existing_by_key = {
        (normalize_subname(r["subname"], zone), r["type"]): r for r in managed
    }
    creates, updates, deletes = [], [], []
    for key, rec in desired.items():
        current = existing_by_key.get(key)
        if current is None:
            creates.append(rec)
            continue
        current_records = sorted(current.get("records") or [])
        ttl = rec["ttl"]
        if (
            current_records == rec["records"]
            and rec["type"] == "CNAME"
            and any(REDIRECT_CENTER in value for value in rec["records"])
        ):
            current_ttl = int(current.get("ttl", 0))
            if current_ttl in (REDIRECT_TTL, REDIRECT_TTL * 4):
                ttl = current_ttl
        if current_records != rec["records"] or int(current.get("ttl", 0)) != ttl:
            updates.append((current, {**rec, "ttl": ttl}))
    for key, current in existing_by_key.items():
        if key not in desired:
            deletes.append(current)
    return creates, updates, deletes


def sync_zone(zone_cfg, secrets, dry_run):
    zone = zone_cfg["domain"]

    configs = load_configs(zone)
    desired = desired_records(configs)
    total_records = sum(len(e["records"]) for e in desired.values())
    print(
        f"\n=== {zone}: {len(desired)} rrset(s), {total_records} record(s) from {len(configs)} subdomain(s)"
    )
    for rec in sorted(desired.values(), key=lambda r: (r["subname"], r["type"])):
        for content in rec["records"]:
            print(
                f"  = {rec['type']} {rec['subname']}.{zone} → {content} (ttl={rec['ttl']})"
            )

    if secrets is None:
        return True

    token = token_for(zone_cfg, secrets)
    status, _ = api("GET", f"/domains/{zone}/", token=token)
    if status == 404:
        raise RuntimeError(
            f"Zone {zone} does not exist in its deSEC account. "
            "Create it on https://desec.io (or POST /domains/), then point the registrar NS to deSEC."
        )
    if status != 200:
        raise RuntimeError(f"could not access zone {zone}: HTTP {status}")

    existing = fetch_all_rrsets(zone, token)
    creates, updates, deletes = diff(existing, desired, zone)

    print(
        f"\nPlan for {zone}: {len(creates)} to create, {len(updates)} to update, {len(deletes)} to delete."
    )
    for rec in creates:
        print(f"  + {rec['type']} {rec['subname']}.{zone} → {' '.join(rec['records'])}")
    for cur, rec in updates:
        print(
            f"  ~ {rec['type']} {rec['subname']}.{zone} (ttl {cur.get('ttl')} → {rec['ttl']})"
        )
    for cur in deletes:
        print(f"  - {cur['type']} {cur['subname']}.{zone}")

    if dry_run:
        return True
    if not creates and not updates and not deletes:
        print(f"Nothing to do for {zone}. DNS is already in sync. ✅")
        return True

    failures = 0
    for rec in creates:
        try:
            api(
                "PATCH",
                f"/domains/{zone}/rrsets/",
                body=[
                    {
                        "subname": rec["subname"],
                        "type": rec["type"],
                        "ttl": rec["ttl"],
                        "records": rec["records"],
                        "comment": rec["comment"],
                    }
                ],
                token=token,
            )
            print(f"created {rec['type']} {rec['subname']}.{zone}")
        except RuntimeError as e:
            failures += 1
            print(e, file=sys.stderr)
    for cur, rec in updates:
        try:
            api(
                "PATCH",
                f"/domains/{zone}/rrsets/",
                body=[
                    {
                        "subname": rec["subname"],
                        "type": rec["type"],
                        "ttl": rec["ttl"],
                        "records": rec["records"],
                        "comment": rec["comment"],
                    }
                ],
                token=token,
            )
            print(f"updated {rec['type']} {rec['subname']}.{zone}")
        except RuntimeError as e:
            failures += 1
            print(e, file=sys.stderr)
    for cur in deletes:
        try:
            subname = normalize_subname(cur["subname"], zone)
            api(
                "PATCH",
                f"/domains/{zone}/rrsets/",
                body=[
                    {
                        "subname": subname,
                        "type": cur["type"],
                        "ttl": 60,
                        "records": [],
                        "comment": cur.get("comment", ""),
                    }
                ],
                token=token,
            )
            print(f"deleted {cur['type']} {cur['subname']}.{zone}")
        except RuntimeError as e:
            failures += 1
            print(e, file=sys.stderr)

    if failures:
        raise RuntimeError(f"{failures} operation(s) failed on {zone}, see logs above")
    print(f"{zone} is now in sync. ✅")
    return True


def upgrade_redirect_ttls(dry_run=False):
    """Upgrade redirect CNAMEs from TTL 900 to 3600 after initial propagation."""
    import datetime

    zones = load_zone_registry()
    secrets = decrypt_secrets()
    upgraded = 0

    for zone_cfg in zones:
        zone = zone_cfg["domain"]
        token = token_for(zone_cfg, secrets)
        rrsets = fetch_all_rrsets(zone, token)

        for rr in rrsets:
            if rr.get("type") != "CNAME":
                continue
            comment = rr.get("comment") or ""
            if not comment.startswith(MANAGED_TAG):
                continue
            records = rr.get("records") or []
            if not any(REDIRECT_CENTER in r for r in records):
                continue
            if rr.get("ttl") != REDIRECT_TTL:
                continue

            created = rr.get("created")
            if not created:
                continue
            try:
                created_dt = datetime.datetime.fromisoformat(
                    created.replace("Z", "+00:00")
                )
            except (ValueError, AttributeError):
                continue

            now = datetime.datetime.now(datetime.timezone.utc)
            age_hours = (now - created_dt).total_seconds() / 3600
            if age_hours < 4:
                continue

            subname = normalize_subname(rr.get("subname", ""), zone)
            print(
                f"  upgrading TTL for {subname}.{zone}: {REDIRECT_TTL} → {REDIRECT_TTL * 4}"
            )

            if dry_run:
                upgraded += 1
                continue

            try:
                api(
                    "PATCH",
                    f"/domains/{zone}/rrsets/",
                    body=[
                        {
                            "subname": subname,
                            "type": "CNAME",
                            "ttl": REDIRECT_TTL * 4,
                            "records": records,
                            "comment": comment,
                        }
                    ],
                    token=token,
                )
                upgraded += 1
                print(f"  upgraded {subname}.{zone}")
            except RuntimeError as e:
                print(f"  ERROR upgrading {subname}.{zone}: {e}", file=sys.stderr)

    print(
        f"\n{upgraded} redirect(s) upgraded."
        if upgraded
        else "\nNo redirects to upgrade."
    )


def main(zone_filter=None):
    dry_run = os.environ.get("OXYD_DRY_RUN") == "true"
    upgrade_ttl = "--upgrade-ttl" in sys.argv

    if dry_run:
        print("DRY RUN mode: no changes will be applied.")

    if upgrade_ttl:
        upgrade_redirect_ttls(dry_run)
        return

    zones = load_zone_registry()
    if zone_filter:
        wanted = zone_filter.lower()
        zones = [z for z in zones if z["domain"].lower() == wanted]
        if not zones:
            raise RuntimeError(f"zone '{wanted}' is not listed in {CONFIG_FILE}")

    secrets = None
    if dry_run:
        print("\nDry run: showing desired state without decrypting secrets.")
    elif os.path.exists(SECRETS_FILE):
        secrets = decrypt_secrets()
    else:
        raise RuntimeError(
            f"{SECRETS_FILE} not found. Create it from config/secrets.example.json and encrypt it "
            "with sops (see MAINTAINER.md), or run with OXYD_DRY_RUN=true to plan without tokens."
        )

    ok = True
    for zone_cfg in zones:
        try:
            sync_zone(zone_cfg, secrets, dry_run)
        except RuntimeError as e:
            ok = False
            print(f"ERROR syncing {zone_cfg['domain']}: {e}", file=sys.stderr)
    if not ok:
        raise RuntimeError("one or more zone(s) failed to sync")
    print("\nAll zones processed.")


if __name__ == "__main__":
    main(zone_filter=os.environ.get("OXYD_ZONE"))
