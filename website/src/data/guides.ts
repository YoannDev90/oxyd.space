export interface Guide {
  slug: string;
  title: string;
  provider: string;
  description: string;
  recordType: 'CNAME' | 'A' | 'AAAA';
  recordValue: string;
  steps: string[];
  notes: string[];
  faq: { q: string; a: string }[];
}

export const guides: Guide[] = [
  {
    slug: 'github-pages',
    title: 'GitHub Pages with a custom subdomain',
    provider: 'GitHub Pages',
    description:
      'Point a free oxyd.space subdomain at a GitHub Pages site and enable HTTPS.',
    recordType: 'CNAME',
    recordValue: 'yourname.github.io',
    steps: [
      'Open your repository on GitHub and go to Settings → Pages.',
      'Under Custom domain, enter the oxyd.space subdomain you want, for example blog.yourname.oxyd.space.',
      'Click Save. GitHub creates a CNAME file in the repository; keep it.',
      'Claim the same subdomain on oxyd.space with record type CNAME and value yourname.github.io.',
      'Wait for DNS to resolve, then tick Enforce HTTPS in GitHub Pages settings.',
    ],
    notes: [
      'Use the username.github.io hostname, not the repository URL.',
      'If you use a custom GitHub Actions deployment, the same CNAME applies.',
      'GitHub Pages can take a few minutes to issue the certificate after DNS resolves.',
    ],
    faq: [
      {
        q: 'Should I use an A record instead?',
        a: 'For a subdomain, a CNAME to yourname.github.io is simpler and survives GitHub IP changes.',
      },
      {
        q: 'The certificate is still pending. What now?',
        a: 'Confirm the CNAME resolves first, then remove and re-add the custom domain in GitHub Pages settings.',
      },
    ],
  },
  {
    slug: 'vercel',
    title: 'Vercel with a custom subdomain',
    provider: 'Vercel',
    description:
      'Connect a Vercel project to a free oxyd.space subdomain using a CNAME.',
    recordType: 'CNAME',
    recordValue: 'cname.vercel-dns.com',
    steps: [
      'Open the project in Vercel and go to Settings → Domains.',
      'Add the oxyd.space subdomain, for example app.yourname.oxyd.space.',
      'Vercel shows the DNS target. For most subdomains it is cname.vercel-dns.com.',
      'Claim the subdomain on oxyd.space with record type CNAME and that target.',
      'Return to Vercel and click Verify. Vercel issues the certificate automatically.',
    ],
    notes: [
      'If Vercel shows a project-specific target, use the value shown in the dashboard.',
      'Do not add an A record next to the CNAME; DNS does not allow both at the same name.',
    ],
    faq: [
      {
        q: 'Can I use the apex domain?',
        a: 'oxyd.space subdomains are not apex domains. A CNAME is the right record for a subdomain.',
      },
      {
        q: 'Why does Vercel say Invalid Configuration?',
        a: 'Check for a typo in the CNAME target and wait for the TTL to expire before retrying.',
      },
    ],
  },
  {
    slug: 'netlify',
    title: 'Netlify with a custom subdomain',
    provider: 'Netlify',
    description:
      'Use a free oxyd.space subdomain for a Netlify site with automatic HTTPS.',
    recordType: 'CNAME',
    recordValue: 'your-site.netlify.app',
    steps: [
      'Open your site in Netlify and go to Site configuration → Domain management.',
      'Click Add a domain and enter the oxyd.space subdomain you want.',
      'Netlify displays the CNAME target, usually your-site.netlify.app.',
      'Claim the subdomain on oxyd.space with record type CNAME and that target.',
      'Wait for Netlify to verify the domain and provision the certificate.',
    ],
    notes: [
      'Use the Netlify site name shown in the dashboard, not the deploy preview URL.',
      'Netlify can manage the certificate automatically once the CNAME resolves.',
    ],
    faq: [
      {
        q: 'Do I need Netlify DNS?',
        a: 'No. A CNAME from oxyd.space to Netlify is enough; you do not need to move the zone.',
      },
      {
        q: 'Can I use a branch deploy?',
        a: 'Yes, but point the CNAME at the branch deploy hostname Netlify gives you.',
      },
    ],
  },
  {
    slug: 'cloudflare-pages',
    title: 'Cloudflare Pages with a custom subdomain',
    provider: 'Cloudflare Pages',
    description:
      'Attach a free oxyd.space subdomain to a Cloudflare Pages project.',
    recordType: 'CNAME',
    recordValue: 'your-project.pages.dev',
    steps: [
      'Open the Pages project in the Cloudflare dashboard.',
      'Go to Custom domains and click Set up a custom domain.',
      'Enter the oxyd.space subdomain, for example docs.yourname.oxyd.space.',
      'Cloudflare shows the CNAME target, usually your-project.pages.dev.',
      'Claim the subdomain on oxyd.space with that CNAME target and wait for activation.',
    ],
    notes: [
      'Cloudflare Pages can proxy traffic, but oxyd.space only publishes DNS records. The proxy toggle is not part of this service.',
      'If you use Cloudflare Tunnel for a homelab, point the CNAME at the tunnel hostname instead.',
    ],
    faq: [
      {
        q: 'Can I use Cloudflare proxy (orange cloud)?',
        a: 'Not through oxyd.space. We publish standard DNS records on deSEC; the proxy setting lives in your own Cloudflare zone.',
      },
      {
        q: 'Why is the domain stuck on Verifying?',
        a: 'Confirm the CNAME target matches the Pages project and that no conflicting record exists.',
      },
    ],
  },
  {
    slug: 'railway',
    title: 'Railway with a custom subdomain',
    provider: 'Railway',
    description:
      'Give a Railway service a stable oxyd.space address with a CNAME.',
    recordType: 'CNAME',
    recordValue: 'your-service.up.railway.app',
    steps: [
      'Open your service in Railway and go to Settings → Networking.',
      'Click Custom Domain and enter the oxyd.space subdomain.',
      'Railway shows the CNAME target for the service.',
      'Claim the subdomain on oxyd.space with record type CNAME and that target.',
      'Wait for Railway to verify the domain and issue the certificate.',
    ],
    notes: [
      'Use the exact target Railway displays; it can differ between services and regions.',
      'If Railway asks for a TXT verification record, add it through the Additional records field when claiming.',
    ],
    faq: [
      {
        q: 'Can I use a port in the CNAME?',
        a: 'No. CNAME values are hostnames only; the service port is handled by Railway.',
      },
      {
        q: 'Do I need a separate www record?',
        a: 'Enable the www prefix when claiming if you want both names to work.',
      },
    ],
  },
  {
    slug: 'render',
    title: 'Render with a custom subdomain',
    provider: 'Render',
    description:
      'Connect a Render web service to an oxyd.space subdomain.',
    recordType: 'CNAME',
    recordValue: 'your-service.onrender.com',
    steps: [
      'Open the service in Render and go to Settings → Custom Domains.',
      'Add the oxyd.space subdomain you want to use.',
      'Render displays the CNAME target, usually your-service.onrender.com.',
      'Claim the subdomain on oxyd.space with record type CNAME and that target.',
      'Return to Render and wait for the certificate to become active.',
    ],
    notes: [
      'Use the onrender.com hostname shown in the dashboard, not the internal service address.',
      'Render may ask you to add a TXT record for domain verification; add it as an additional record.',
    ],
    faq: [
      {
        q: 'Can I use a static site?',
        a: 'Yes. The same CNAME works for static sites and web services.',
      },
      {
        q: 'Why does Render show a warning?',
        a: 'The CNAME may not have propagated yet. Wait a few minutes and click Verify again.',
      },
    ],
  },
  {
    slug: 'fly-io',
    title: 'Fly.io with a custom subdomain',
    provider: 'Fly.io',
    description:
      'Use a free oxyd.space subdomain for a Fly.io application.',
    recordType: 'CNAME',
    recordValue: 'your-app.fly.dev',
    steps: [
      'Run fly certs add yourname.oxyd.space for your app, or add the domain in the Fly.io dashboard.',
      'Fly.io prints the DNS target to use, usually your-app.fly.dev.',
      'Claim the subdomain on oxyd.space with record type CNAME and that target.',
      'Run fly certs show yourname.oxyd.space to check the certificate status.',
    ],
    notes: [
      'For a subdomain, a CNAME to the Fly.io target is the usual setup.',
      'If Fly.io gives you A/AAAA addresses instead, claim those records directly.',
    ],
    faq: [
      {
        q: 'Can I use a wildcard certificate?',
        a: 'Fly.io manages the certificate for the hostname you add; use the exact hostname in the claim.',
      },
      {
        q: 'Do I need a dedicated IPv4?',
        a: 'Not for a CNAME setup. Follow the target Fly.io shows for your app.',
      },
    ],
  },
  {
    slug: 'homelab',
    title: 'Homelab and self-hosted services',
    provider: 'Homelab',
    description:
      'Expose Nextcloud, Uptime Kuma, Home Assistant or another self-hosted service on a free subdomain.',
    recordType: 'A',
    recordValue: '203.0.113.42',
    steps: [
      'Decide whether the service has a public IPv4 address, a public IPv6 address, or sits behind a tunnel.',
      'For a public IPv4, claim an A record with your address. For IPv6, use AAAA.',
      'For CGNAT or a dynamic IP, use a tunnel such as Cloudflare Tunnel and claim a CNAME to the tunnel hostname.',
      'Add the oxyd.space subdomain as an allowed host or custom domain in the service.',
      'Open the URL from outside your network to confirm DNS and TLS both work.',
    ],
    notes: [
      'Never expose a service without authentication. A public DNS name is visible to scanners immediately.',
      'If your ISP gives you a dynamic address, use a tunnel or a DDNS setup instead of a hard-coded A record.',
      'For Nextcloud, add the subdomain to trusted_domains before testing.',
    ],
    faq: [
      {
        q: 'Can I point it at a private 192.168 address?',
        a: 'No. Public DNS must point at a publicly reachable address or a tunnel hostname.',
      },
      {
        q: 'Can I get a wildcard?',
        a: 'No. Claim each hostname you need; wildcard records are not supported.',
      },
      {
        q: 'Can I use MX for email?',
        a: 'MX records are not supported yet. Use a mail provider that gives you its own hostname.',
      },
    ],
  },
];

export const guideBySlug = (slug: string) => guides.find((g) => g.slug === slug);
