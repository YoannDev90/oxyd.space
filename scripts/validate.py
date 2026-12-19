#!/usr/bin/env python3
import ipaddress
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

DOMAINS_DIR = "domains"
CONFIG_FILE = os.path.join("config", "domains.json")
RESERVED_FILE = os.path.join("config", "reserved_names.txt")
DEFAULT_ZONE = "oxyd.space"
MAX_LABELS = 4
MAX_DOMAINS_PER_USER = 10
MAX_RECORDS = 10
ALLOWED_TYPES = {"CNAME", "A", "AAAA", "TXT"}
REDIRECT_STATUSES = {"301", "302", "307", "308"}
TTL_MIN, TTL_MAX = 60, 86400
TIMEOUT = 10
MARKER = "<!-- oxyd-validator-report -->"

LABEL_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
USERNAME_RE = re.compile(r"^[a-zA-Z\d](?:[a-zA-Z\d]|-(?=[a-zA-Z\d])){0,38}$")
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
HOSTNAME_LABEL_RE = re.compile(r"^[a-z0-9]([a-z0-9_-]{0,61}[a-z0-9])?$")


def load_reserved():
    names = set()
    try:
        with open(RESERVED_FILE, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip().lower()
                if line and not line.startswith("#"):
                    names.add(line)
    except FileNotFoundError:
        print(f"warning: {RESERVED_FILE} not found, no reserved names loaded")
    return names


RESERVED = load_reserved()


def load_zones():
    try:
        with open(CONFIG_FILE, encoding="utf-8") as fh:
            data = json.load(fh)
    except (FileNotFoundError, json.JSONDecodeError):
        print(
            f"warning: {CONFIG_FILE} missing or invalid, falling back to '{DEFAULT_ZONE}'"
        )
        return [DEFAULT_ZONE]
    zones = [
        entry["domain"].lower()
        for entry in (data.get("zones") or [])
        if isinstance(entry, dict) and isinstance(entry.get("domain"), str)
    ]
    if not zones:
        print(
            f"warning: no zones listed in {CONFIG_FILE}, falling back to '{DEFAULT_ZONE}'"
        )
        return [DEFAULT_ZONE]
    return zones


ZONES = load_zones()


def iter_config_paths():
    """Yield (zone, stem, path) for every subdomain config file."""
    if not os.path.isdir(DOMAINS_DIR):
        return
    for zdir in sorted(os.listdir(DOMAINS_DIR)):
        zpath = os.path.join(DOMAINS_DIR, zdir)
        if not os.path.isdir(zpath) or zdir.startswith(("_", ".")):
            continue
        for fname in sorted(os.listdir(zpath)):
            if fname.endswith(".json") and not fname.startswith(("_", ".")):
                yield zdir.lower(), fname[:-5], os.path.join(zpath, fname)


def config_relpath(zone, stem):
    """Repo-relative path used both on disk and against the GitHub API."""
    return f"{DOMAINS_DIR}/{zone}/{stem}.json"


def count_owner_domains(owner):
    owner = (owner or "").lower()
    total = 0
    for _, _, path in iter_config_paths():
        with open(path, encoding="utf-8") as fh:
            if (parse_owner(fh.read()) or "").lower() == owner:
                total += 1
    return total


def is_valid_label(label):
    return bool(LABEL_RE.match(label)) and not label.startswith("xn--")


def is_valid_hostname(value):
    if not isinstance(value, str) or not (0 < len(value.rstrip(".")) <= 253):
        return False
    labels = value.rstrip(".").lower().split(".")
    if len(labels) < 2:
        return False
    if not all(HOSTNAME_LABEL_RE.match(line) for line in labels):
        return False
    return bool(re.fullmatch(r"[a-z]{2,63}", labels[-1]))


def git(*args):
    proc = subprocess.run(["git", *args], capture_output=True, text=True)
    return proc.stdout if proc.returncode == 0 else None


def base_domain_paths(base_sha):
    out = git("ls-tree", "-r", "--name-only", base_sha, DOMAINS_DIR + "/")
    return [line for line in out.splitlines() if line.strip()] if out else []


def base_file_content(base_sha, path):
    return git("show", f"{base_sha}:{path}")


def parse_owner(content):
    try:
        owner = json.loads(content).get("owner")
        if isinstance(owner, dict) and isinstance(owner.get("github"), str):
            return owner["github"]
    except (json.JSONDecodeError, AttributeError):
        pass
    return None


def api_request(url, token=None, method="GET", body=None):
    data = None
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as res:
            raw = res.read().decode()
            return res.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        try:
            return e.code, json.loads(raw)
        except json.JSONDecodeError:
            return e.code, None


def gh_paginate(path, token):
    items, page = [], 1
    while True:
        status, batch = api_request(
            f"https://api.github.com/{path}?per_page=100&page={page}", token=token
        )
        if status != 200 or not isinstance(batch, list):
            raise RuntimeError(f"GitHub API {path} failed: HTTP {status}")
        items.extend(batch)
        if len(batch) < 100:
            return items
        page += 1


class UserIdentityCache:
    def __init__(self, token=None):
        self.token = token
        self.cache = {}

    def get_id(self, login):
        key = login.lower()
        if key not in self.cache:
            status, data = api_request(
                f"https://api.github.com/users/{login}", token=self.token
            )
            if status == 404:
                self.cache[key] = ("error", f"'{login}' is not a valid GitHub username")
            elif status != 200 or not isinstance(data, dict):
                self.cache[key] = ("unavailable", f"HTTP {status}")
            else:
                self.cache[key] = ("ok", data["id"])
        return self.cache[key]


def validate_redirect(destination, status=None):
    errors = []
    if not isinstance(destination, str) or not destination.strip():
        return ['"redirect_to" must be a non-empty URL']
    destination = destination.strip()
    if any(ch.isspace() for ch in destination):
        errors.append('"redirect_to" must not contain whitespace')
    try:
        parsed = urllib.parse.urlparse(destination)
        _ = parsed.port
    except ValueError as e:
        return [f'"redirect_to" has an invalid port: {e}']
    if parsed.scheme not in ("http", "https"):
        errors.append('"redirect_to" must use http:// or https://')
    if parsed.fragment:
        errors.append('"redirect_to" must not contain a fragment (#...)')
    if parsed.username or parsed.password:
        errors.append('"redirect_to" must not contain credentials')
    host = parsed.hostname or ""
    if not host:
        errors.append('"redirect_to" must include a hostname')
    elif len(host) > 253:
        errors.append('"redirect_to" hostname is too long')
    status = str(status if status is not None else "301")
    if status not in REDIRECT_STATUSES:
        errors.append(f'"redirect_status" must be one of {sorted(REDIRECT_STATUSES)}')
    if errors:
        return errors
    try:
        import update_dns as udn

        udn.build_redirect_cname(destination, status)
    except (RuntimeError, TypeError, ValueError) as e:
        errors.append(f'"redirect_to" cannot be encoded: {e}')
    return errors


def validate_config(name_labels, raw_json, *, expected_owner=None, users=None):
    errors, warnings = [], []
    try:
        cfg = json.loads(raw_json)
    except json.JSONDecodeError as e:
        return [f"invalid JSON: {e}"], warnings
    if not isinstance(cfg, dict):
        return ["root must be a JSON object"], warnings

    is_redirect = "redirect_to" in cfg
    allowed_keys = (
        ("owner", "redirect_to", "redirect_status")
        if is_redirect
        else ("owner", "records", "www")
    )
    for key in cfg:
        if key not in allowed_keys:
            errors.append(f'unknown top-level key "{key}"')

    owner = cfg.get("owner")
    if not isinstance(owner, dict):
        errors.append('"owner" object is required')
        owner = {}
    for key in owner:
        if key not in ("github", "github_id", "name", "email", "url"):
            errors.append(f'unknown owner field "{key}"')
    github = owner.get("github")
    github_id = owner.get("github_id")
    if not isinstance(github, str) or not USERNAME_RE.match(github):
        errors.append('"owner.github" must be a valid GitHub username')
    if isinstance(github_id, bool) or not isinstance(github_id, int) or github_id < 1:
        errors.append(
            '"owner.github_id" must be your numeric GitHub user ID (integer > 0)'
        )
    if "name" in owner and (
        not isinstance(owner["name"], str) or not (1 <= len(owner["name"]) <= 100)
    ):
        errors.append('"owner.name" must be a string of 1-100 characters')
    if "email" in owner:
        email = owner["email"]
        if not isinstance(email, str) or not EMAIL_RE.match(email or ""):
            errors.append('"owner.email" must be a valid email address')
    if "url" in owner:
        url = owner["url"]
        if not isinstance(url, str) or not url.startswith("https://") or len(url) > 200:
            errors.append('"owner.url" must be an https:// URL (max 200 chars)')
    if "www" in cfg and not isinstance(cfg["www"], bool):
        errors.append('"www" must be true or false')

    if (
        expected_owner
        and isinstance(github, str)
        and github.lower() != expected_owner.lower()
    ):
        errors.append(f'"owner.github" must be your own account ({expected_owner})')

    if (
        users
        and isinstance(github, str)
        and USERNAME_RE.match(github)
        and isinstance(github_id, int)
        and not isinstance(github_id, bool)
    ):
        state, value = users.get_id(github)
        if state == "error":
            errors.append(f"identity check failed: {value}")
        elif state == "unavailable":
            warnings.append(f"could not verify github_id ({value}), continuing anyway")
        elif value != github_id:
            errors.append(
                f"github_id mismatch: {github}'s real ID is {value}, file says {github_id}"
            )

    if is_redirect:
        for key in ("records", "www"):
            if key in cfg:
                errors.append(f'"{key}" cannot be combined with "redirect_to"')
        errors.extend(
            validate_redirect(cfg.get("redirect_to"), cfg.get("redirect_status", "301"))
        )
        return errors, warnings

    records = cfg.get("records")
    if not isinstance(records, list) or len(records) == 0:
        errors.append('"records" must be a non-empty array')
        records = []
    elif len(records) > MAX_RECORDS:
        errors.append(f"too many records (max {MAX_RECORDS})")
    for i, rec in enumerate(records):
        ref = f"records[{i}]"
        if not isinstance(rec, dict):
            errors.append(f"{ref} must be an object")
            continue
        for key in rec:
            if key not in ("type", "value", "ttl"):
                errors.append(f'{ref}: unknown field "{key}"')
        rtype = rec.get("type")
        value = rec.get("value")
        if rtype not in ALLOWED_TYPES:
            errors.append(f"{ref}: type must be one of {sorted(ALLOWED_TYPES)}")
            continue
        if isinstance(value, str):
            value = value.strip()
        if rtype == "CNAME":
            normalized = value.rstrip(".") if isinstance(value, str) else value
            if not is_valid_hostname(normalized):
                errors.append(f"{ref}: invalid CNAME target hostname")
        elif rtype == "A":
            try:
                if ipaddress.ip_address(value).version != 4:
                    raise ValueError
            except (ValueError, TypeError):
                errors.append(f"{ref}: value must be a valid IPv4 address")
        elif rtype == "AAAA":
            try:
                if ipaddress.ip_address(value).version != 6:
                    raise ValueError
            except (ValueError, TypeError):
                errors.append(f"{ref}: value must be a valid IPv6 address")
        elif rtype == "TXT":
            if not isinstance(value, str) or not (1 <= len(value) <= 255):
                errors.append(f"{ref}: TXT value must be a string of 1-255 characters")
        if "ttl" in rec:
            ttl = rec["ttl"]
            if (
                isinstance(ttl, bool)
                or not isinstance(ttl, int)
                or not (TTL_MIN <= ttl <= TTL_MAX)
            ):
                errors.append(
                    f"{ref}: ttl must be an integer between {TTL_MIN} and {TTL_MAX}"
                )

    if records and not any(
        isinstance(r, dict) and r.get("type") == "CNAME" for r in records
    ):
        warnings.append(
            "no CNAME record: make sure you know how to use A/AAAA/TXT records"
        )
    return errors, warnings


def validate_name(stem, zone=None):
    zone = (zone or DEFAULT_ZONE).strip().lower()
    errors = []
    labels = stem.split(".")
    if len(labels) > MAX_LABELS:
        errors.append(
            f"'{stem}' has too many levels (max {MAX_LABELS}, e.g. s1.service.yourname)"
        )
    for label in labels:
        if not is_valid_label(label):
            errors.append(
                f"'{label}' is not a valid label (a-z, 0-9, hyphens; no leading/trailing hyphen)"
            )
    if labels and labels[-1].lower() in RESERVED:
        errors.append(
            f"'{labels[-1]}' is reserved and cannot end a name; put your own namespace last instead, "
            f"e.g. {'.'.join(labels[:-1] + ['yourname'])}.{DEFAULT_ZONE}"
        )
    if len(f"{stem}.{zone}") > 253:
        errors.append(f"'{stem}.{zone}' is too long (max 253 characters)")
    if len(stem) + len(".json") > 255:
        errors.append(f"'{stem}' is too long for a config filename (max 255 bytes)")
    return errors


def check_reachability(targets):
    results = []
    for target in targets[:10]:
        req = urllib.request.Request(f"https://{target}/", method="HEAD")
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as _:
                results.append((target, True))
        except urllib.error.HTTPError:
            results.append((target, True))
        except Exception:
            results.append((target, False))
    return results


def build_report(rows, problems_count):
    lines = [MARKER, "## 🧪 Validation report", ""]
    if rows:
        lines += ["| File | Status | Details |", "|---|---|---|"]
        for path, ok, details in rows:
            icon = "✅" if ok else "❌"
            lines.append(f"| `{path}` | {icon} | {details or 'looks good'} |")
    else:
        lines.append("No subdomain registration found.")
    lines.append("")
    if problems_count:
        lines.append(f"**{problems_count} blocking issue(s).**")
    else:
        lines.append("**All checks passed.** ✅")
    return "\n".join(lines)


def validate_from_args(args):
    """Validate a subdomain registration from CLI arguments.

    Args:
        args: dict with keys: action, subdomain, zone, record_type, record_value,
              extra_records (optional list of dicts), www (optional bool),
              github_user (optional str), github_id (optional int)

    Returns:
        dict with keys: valid (bool), errors (list), warnings (list)
    """
    errors, warnings = [], []
    action = args.get("action", "")
    stem = (args.get("subdomain") or "").strip().lower()
    zone = (args.get("zone") or DEFAULT_ZONE).strip().lower()
    rtype = (args.get("record_type") or "").strip().upper()
    rvalue = (args.get("record_value") or "").strip()
    extra = args.get("extra_records") or []
    www = args.get("www", False)
    github_user = args.get("github_user")

    if action not in ("register", "update", "delete"):
        errors.append(f"action must be register, update, or delete (got '{action}')")
        return {"valid": False, "errors": errors, "warnings": warnings}

    if zone not in ZONES:
        errors.append(f"unknown zone '{zone}' (not in {CONFIG_FILE})")

    if not stem:
        errors.append("subdomain is required")

    if action == "delete":
        if errors:
            return {"valid": False, "errors": errors, "warnings": warnings}
        name_errs = validate_name(stem, zone)
        if name_errs:
            errors.extend(name_errs)
        return {"valid": not errors, "errors": errors, "warnings": warnings}

    if rtype not in ALLOWED_TYPES:
        errors.append(f"record type must be one of {sorted(ALLOWED_TYPES)}")

    if not rvalue:
        errors.append("record value is required")
    elif rtype == "CNAME":
        if not is_valid_hostname(rvalue.rstrip(".")):
            errors.append("invalid CNAME target hostname")
    elif rtype == "A":
        try:
            if ipaddress.ip_address(rvalue).version != 4:
                raise ValueError
        except (ValueError, TypeError):
            errors.append("value must be a valid IPv4 address")
    elif rtype == "AAAA":
        try:
            if ipaddress.ip_address(rvalue).version != 6:
                raise ValueError
        except (ValueError, TypeError):
            errors.append("value must be a valid IPv6 address")
    elif rtype == "TXT":
        if not isinstance(rvalue, str) or not (1 <= len(rvalue) <= 255):
            errors.append("TXT value must be 1-255 characters")

    records = [{"type": rtype, "value": rvalue}]
    for i, extra_rec in enumerate(extra):
        ert = (extra_rec.get("type") or "").strip().upper()
        erv = (extra_rec.get("value") or "").strip()
        if ert not in ALLOWED_TYPES:
            errors.append(
                f"additional record {i}: type must be one of {sorted(ALLOWED_TYPES)}"
            )
            continue
        rec = {"type": ert, "value": erv}
        if "ttl" in extra_rec:
            ttl = extra_rec["ttl"]
            if (
                isinstance(ttl, bool)
                or not isinstance(ttl, int)
                or not (TTL_MIN <= ttl <= TTL_MAX)
            ):
                errors.append(f"additional record {i}: ttl must be {TTL_MIN}-{TTL_MAX}")
            else:
                rec["ttl"] = ttl
        records.append(rec)

    seen = set()
    for rec in records:
        key = (
            rec["type"],
            rec["value"].lower() if rec["type"] != "TXT" else rec["value"],
        )
        if key in seen:
            errors.append(f"duplicate record: {rec['type']} {rec['value']}")
        seen.add(key)

    if stem:
        name_errs = validate_name(stem, zone)
        if name_errs:
            errors.extend(name_errs)

    if www is not None and not isinstance(www, bool):
        errors.append('"www" must be true or false')
    elif www and stem and len(f"www.{stem}.{zone}") > 253:
        errors.append(f"www.{stem}.{zone} is too long (max 253 characters)")

    if github_user and action == "register":
        count = count_owner_domains(github_user)
        if count >= MAX_DOMAINS_PER_USER:
            errors.append(f"domain limit reached ({MAX_DOMAINS_PER_USER} max)")

    return {"valid": not errors, "errors": errors, "warnings": warnings}


def run_json_cli():
    """CLI mode: validate.py --json --action ACTION --subdomain NAME --zone ZONE
    --record-type TYPE --record-value VALUE [--www] [--extra-json JSON]
    [--github-user USER] [--github-id ID]
    """
    args = sys.argv[1:]
    if "--json" not in args:
        return None
    parsed = {}
    i = 0
    while i < len(args):
        if args[i] == "--json":
            i += 1
        elif args[i] == "--action" and i + 1 < len(args):
            parsed["action"] = args[i + 1]
            i += 2
        elif args[i] == "--subdomain" and i + 1 < len(args):
            parsed["subdomain"] = args[i + 1]
            i += 2
        elif args[i] == "--zone" and i + 1 < len(args):
            parsed["zone"] = args[i + 1]
            i += 2
        elif args[i] == "--record-type" and i + 1 < len(args):
            parsed["record_type"] = args[i + 1]
            i += 2
        elif args[i] == "--record-value" and i + 1 < len(args):
            parsed["record_value"] = args[i + 1]
            i += 2
        elif args[i] == "--www":
            parsed["www"] = True
            i += 1
        elif args[i] == "--extra-json" and i + 1 < len(args):
            parsed["extra_records"] = json.loads(args[i + 1])
            i += 2
        elif args[i] == "--github-user" and i + 1 < len(args):
            parsed["github_user"] = args[i + 1]
            i += 2
        elif args[i] == "--github-id" and i + 1 < len(args):
            parsed["github_id"] = int(args[i + 1])
            i += 2
        else:
            i += 1
    result = validate_from_args(parsed)
    print(json.dumps(result))
    return 0 if result["valid"] else 1


def run_local_mode():
    files = list(iter_config_paths())
    if not files:
        print(f"No subdomain files under {DOMAINS_DIR}/<zone>/, nothing to validate.")
        return 0
    problems = []
    configs_by_zone = {}
    for zone, stem, path in files:
        if zone not in ZONES:
            problems.append(
                f"{path}: unknown zone '{zone}' (not listed in {CONFIG_FILE})"
            )
        errs = validate_name(stem, zone)
        with open(path, encoding="utf-8") as fh:
            raw = fh.read()
        cfg_errs, _ = validate_config(stem, raw)
        errs.extend(cfg_errs)
        problems.extend(f"{path}: {e}" for e in errs)
        try:
            cfg = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if isinstance(cfg, dict):
            if cfg.get("www") is True and len(f"www.{stem}.{zone}") > 253:
                problems.append(
                    f"{path}: www.{stem}.{zone} is too long (max 253 characters)"
                )
            configs_by_zone.setdefault(zone, []).append((stem, cfg))
    if not problems:
        import update_dns as udn

        for zone, configs in configs_by_zone.items():
            try:
                udn.desired_records(configs)
            except RuntimeError as e:
                problems.append(f"{zone}: {e}")
    for p in problems:
        print(f"❌ {p}")
    if problems:
        print(f"\nValidation FAILED with {len(problems)} problem(s).")
        return 1
    zones_touched = sorted({z for z, _, _ in files})
    print(
        f"All {len(files)} domain file(s) across {len(zones_touched)} zone(s) are valid. ✅"
    )
    return 0


def main():
    json_result = run_json_cli()
    if json_result is not None:
        sys.exit(json_result)
    sys.exit(run_local_mode())


if __name__ == "__main__":
    main()
