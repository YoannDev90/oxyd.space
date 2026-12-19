<p align="center">
  <a href="https://oxyd.space/claim">
    <img src="website/public/banner.png" alt="oxyd.space — free subdomains for builders" width="100%">
  </a>
</p>

<h1 align="center">oxyd.space</h1>

<p align="center">
  Free subdomains for developers, homelabs, and side projects.<br>
  Pick a name, point it anywhere, and get a real address for your work.
</p>

<p align="center">
  <a href="https://oxyd.space/claim"><b>Claim a subdomain</b></a>
  &nbsp;·&nbsp;
  <a href="https://oxyd.space/guides">Guides</a>
  &nbsp;·&nbsp;
  <a href="https://oxyd.space/checker">Availability</a>
  &nbsp;·&nbsp;
  <a href="https://oxyd.space/policy">Policy</a>
  &nbsp;·&nbsp;
  <a href="https://status.oxyd.space">Status</a>
</p>

<p align="center">
  <a href="https://github.com/YoannDev90/oxyd.space/stargazers"><img alt="GitHub stars" src="https://img.shields.io/github/stars/YoannDev90/oxyd.space?style=flat-square&label=stars&color=22d3ee"></a>
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-22d3ee?style=flat-square"></a>
  <a href="https://github.com/YoannDev90/oxyd.space/actions/workflows/lint.yml"><img alt="Lint" src="https://github.com/YoannDev90/oxyd.space/actions/workflows/lint.yml/badge.svg"></a>
  <a href="https://github.com/YoannDev90/oxyd.space/actions/workflows/deploy.yml"><img alt="Deploy" src="https://github.com/YoannDev90/oxyd.space/actions/workflows/deploy.yml/badge.svg"></a>
  <img alt="No star requirement" src="https://img.shields.io/badge/star%20requirement-none-34d399?style=flat-square">
</p>

> **The short version:** `yourname.oxyd.space` is free. No ads, no paid tier, no star requirement, no pull request. Pick a name, choose where it points, and open the pre-filled issue. The bot verifies your GitHub identity, commits the record, and publishes DNS.

## Why oxyd.space?

- **No star gate.** Your DNS does not stop working if you unstar the repository. If the project is useful, star it because you want to help other people find it.
- **Transparent by default.** Every subdomain is a JSON file in this public repository. The owner, records, and full git history are readable by anyone.
- **Built for real projects.** CNAME for hosting, A/AAAA for servers, TXT for verification, up to four levels, optional `www` mirror, and a CLI for automation.
- **Honest about lifetime.** `oxyd.space` is renewed annually. The [continuity policy](https://oxyd.space/policy#lifetime) explains what happens if the zone ever changes, instead of pretending a free subdomain is a permanent TLD.

## Claim a subdomain

### The fast path

1. Open [oxyd.space/claim](https://oxyd.space/claim).
2. Choose a name, record type, and target.
3. Review the pre-filled GitHub issue and submit it.

The bot verifies your GitHub user ID, applies the naming rules, commits `domains/<zone>/<name>.json`, and pushes the records to deSEC. Most names resolve in about five minutes.

### The standard issue form

Prefer the native form? Use the [Subdomain registration template](https://github.com/YoannDev90/oxyd.space/issues/new?template=register.yml&labels=registration).

| Field | What to enter |
|---|---|
| Request type | Register, update or delete |
| Base domain | `oxyd.space` |
| Subdomain | Up to four labels, e.g. `api.yourname` |
| Record type + value | CNAME, A, AAAA or TXT |
| Additional records | Optional, one per line: `TYPE VALUE [ttl=3600]` |
| Enable www prefix | Also publish `www.<subdomain>` |

Your GitHub user ID is verified against the GitHub API. Ownership is tied to the account that opened the request.

### The CLI

```bash
cd cli
cargo build --release

./target/release/oxyd login
./target/release/oxyd subdomain create \
  --name myapp.yourname \
  --type CNAME \
  --value yourname.github.io

./target/release/oxyd subdomain list
./target/release/oxyd subdomain delete --name myapp.yourname
```

The CLI pre-validates against the same rules as the bot, then opens a GitHub issue. JSON output is available with `--json` for CI/CD and infrastructure tooling.

## Guides

Exact records for the most common hosts:

| Provider | Record | Guide |
|---|---|---|
| GitHub Pages | CNAME → `yourname.github.io` | [GitHub Pages](https://oxyd.space/guides/github-pages) |
| Vercel | CNAME → `cname.vercel-dns.com` | [Vercel](https://oxyd.space/guides/vercel) |
| Netlify | CNAME → `your-site.netlify.app` | [Netlify](https://oxyd.space/guides/netlify) |
| Cloudflare Pages | CNAME → `your-project.pages.dev` | [Cloudflare Pages](https://oxyd.space/guides/cloudflare-pages) |
| Railway | CNAME → value from Railway | [Railway](https://oxyd.space/guides/railway) |
| Render | CNAME → value from Render | [Render](https://oxyd.space/guides/render) |
| Fly.io | CNAME → value from Fly.io | [Fly.io](https://oxyd.space/guides/fly-io) |
| Homelab / Nextcloud | A, AAAA or tunnel CNAME | [Homelab](https://oxyd.space/guides/homelab) |

Using something else? Any host that gives you a CNAME target works. For servers, use A or AAAA. For verification, use TXT.

## Supported records

| Type | Use it for | Notes |
|---|---|---|
| `CNAME` | GitHub Pages, Vercel, Netlify, Cloudflare Pages, tunnels | One CNAME per name; no A/AAAA/TXT at the same name |
| `A` | IPv4 servers | Can coexist with TXT |
| `AAAA` | IPv6 servers | Can coexist with TXT |
| `TXT` | Search Console, domain verification, SPF-style strings | Quote values with spaces when using the issue form |

Optional features:

- up to **4 levels**: `s1.service.yourname.oxyd.space`;
- optional **`www` mirror** of all records;
- **TTL** between 60 and 86400 seconds (default 3600);
- **10 subdomains** per GitHub account.

MX records and NS delegation are not available yet.

## Naming rules

- Lowercase letters `a-z`, digits `0-9`, and hyphens.
- No leading or trailing hyphen; 1–63 characters per label.
- Up to four labels, and the full name must fit in 253 characters.
- Reserved names ([`config/reserved_names.txt`](config/reserved_names.txt)) cannot be the **last** label:

| Request | Result |
|---|---|
| `nextcloud.oxyd.space` | reserved top-level name |
| `yoann.nextcloud.oxyd.space` | cannot end with a reserved word |
| `nextcloud.yoann.oxyd.space` | personal instance of Nextcloud |
| `s1.nextcloud.yoann.oxyd.space` | deeper nesting is fine |

Updates and deletes are accepted only from the current owner. Transfers are not automated.

## How it works

```mermaid
flowchart LR
    A[Claim form or issue] --> B[GitHub Actions]
    B --> C{Checks pass?}
    C -->|no| D[Issue closed with reasons]
    C -->|yes| E[Commit domains/zone/name.json]
    E --> F[Sync rrsets to deSEC]
    F --> G[(oxyd.space zone)]
    G --> H[yourname.oxyd.space resolves]
```

The registry is the repository. There is no hidden database: the config file is the source of truth, and the git history is the audit log.

```json
{
  "owner": {
    "github": "your-github-username",
    "github_id": 12345678
  },
  "records": [
    { "type": "CNAME", "value": "your-github-username.github.io" }
  ],
  "www": false
}
```

Owner fields:

| Field | Required | Description |
|---|---|---|
| `github` | yes | Set automatically to the issue author |
| `github_id` | yes | Numeric ID, verified against the GitHub API |
| `www` | no | Mirror all records onto `www.<subdomain>` |
| `records[].ttl` | no | Integer between 60 and 86400 |

## Domain lifetime

`oxyd.space` is renewed annually. We do **not** promise “forever”: a free subdomain is not a top-level domain, and the project depends on one domain registration and free infrastructure.

What the project commits to:

- publishing a migration plan at least **12 months** before any zone change;
- keeping old names as **permanent redirects** if the zone ever changes;
- keeping the registry and its history public so you can verify what changed.

If that is not enough for a critical service, use a domain you own. For a portfolio, a demo, a homelab or a side project, `oxyd.space` is designed to be a practical free option. Full details: [continuity policy](https://oxyd.space/policy#lifetime).

## Self-hosting and partner zones

`oxyd.space` is the flagship zone, but the same bot can manage other domains. A domain owner creates a deSEC account and zone, provides an API token, and adds the zone to [`config/domains.json`](config/domains.json). The issue form dropdown and `config/secrets.enc.json` must be kept in sync.

See [MAINTAINER.md](MAINTAINER.md) for the full setup, moderation and operations guide.

## Security and abuse

- Do not use a subdomain for phishing, malware, spam, harassment, illegal content or trademark infringement.
- Report abuse with the [private security advisory form](https://github.com/YoannDev90/oxyd.space/security/advisories/new) or an issue titled `Abuse report: <subdomain>`.
- Do not open a public issue for a vulnerability. See [SECURITY.md](SECURITY.md).

## Contributing

Contributions are welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md), then open a focused pull request.

```bash
cd website && npm install && npm run dev   # site at http://localhost:4321
python tests/test_integration.py            # Python checks
python scripts/validate.py                  # validate domain configs
cd cli && cargo test                        # Rust CLI
```

## Roadmap

- [ ] Instant web claim without opening an issue
- [ ] Email forwarding / MX support
- [ ] More partner zones
- [ ] Public uptime and DNS history
- [ ] Terraform / Pulumi provider

Have a use case that is not covered? Open an issue with the details. The internal [launch playbook](docs/launch.md) lists the distribution and trust checklist.

## Star the project

If `oxyd.space` gave you a useful address, a star helps other developers find it. It is never required to claim or keep a subdomain.

<p align="center">
  <a href="https://github.com/YoannDev90/oxyd.space/stargazers"><b>⭐ Star oxyd.space</b></a>
</p>

## License

MIT — see [LICENSE](LICENSE).
