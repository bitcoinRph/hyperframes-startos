// StartOS's addressInfo may include scoped link-local IPv6 URLs such as
// http://studio@[fe80::1%3]:54072. WHATWG URL rejects the zone identifier.
// Browsers cannot use these addresses as ordinary origins, so omit only that
// narrow class from the Studio Host allowlist. Never widen the allowlist to '*'.
function isScopedLinkLocalIpv6(url: string): boolean {
  const match =
    /^https?:\/\/(?:studio@)?\[([0-9a-f:]+)%([1-9][0-9]*)\]:([1-9][0-9]{0,4})$/i.exec(
      url,
    )
  if (!match) return false
  const first = Number.parseInt(match[1].split(':')[0], 16)
  if (first < 0xfe80 || first > 0xfebf) return false
  // The address *minus the zone ID* must still parse as real IPv6. This
  // rejects malformed bracket contents instead of hiding another bad URL.
  new URL(url.replace(`%${match[2]}`, ''))
  return true
}

export function allowedStudioHosts(urls: readonly string[]): string[] {
  const hostnames = new Set<string>()
  for (const url of urls) {
    if (isScopedLinkLocalIpv6(url)) continue
    const parsed = new URL(url)
    if (
      !['http:', 'https:'].includes(parsed.protocol) ||
      !parsed.hostname ||
      parsed.password ||
      parsed.pathname !== '/' ||
      parsed.search ||
      parsed.hash
    ) {
      throw new TypeError('Invalid Studio URL from StartOS host bindings')
    }
    hostnames.add(parsed.hostname)
  }
  return [...hostnames]
}
