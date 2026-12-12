/**
 * Tenant (school portal) resolution — ADR-015.
 *
 * Order:
 *   1. ?school=<slug> query param (local dev / previews). Remembered for the
 *      browser tab in sessionStorage so in-app navigation keeps the tenant.
 *      ?school= (empty) clears it.
 *   2. VITE_TENANT_OVERRIDE env var (local dev).
 *   3. Subdomain: {slug}.{VITE_TENANT_ROOT_DOMAIN}.
 *   Otherwise → null (root B2C site).
 *
 * This only decides which branding to show and which X-Tenant-Slug header to
 * send. The backend checks the caller's real school on every request.
 */

const SLUG_RE = /^[a-z0-9](?:[a-z0-9-]{1,38}[a-z0-9])$/
const RESERVED = new Set(['www', 'api', 'app', 'admin', 'mail', 'static', 'staging', 'dev'])
const SESSION_KEY = 'sp_tenant_slug'

export function isValidSlug(slug) {
    return typeof slug === 'string' && SLUG_RE.test(slug) && !RESERVED.has(slug)
}

export function slugFromHost(hostname, rootDomain) {
    if (!hostname || !rootDomain) return null
    const host = hostname.toLowerCase().replace(/\.$/, '')
    const root = rootDomain.toLowerCase().replace(/^\.+|\.+$/g, '')
    const suffix = `.${root}`
    if (!host.endsWith(suffix)) return null
    const sub = host.slice(0, -suffix.length)
    if (!sub || sub.includes('.')) return null
    return isValidSlug(sub) ? sub : null
}

function safeSession(fn) {
    try { return fn(window.sessionStorage) } catch { return null }
}

export function resolveTenantSlug({
    location = window.location,
    env = import.meta.env,
} = {}) {
    const params = new URLSearchParams(location.search)
    if (params.has('school')) {
        const q = (params.get('school') || '').trim().toLowerCase()
        if (!q) {
            safeSession((s) => s.removeItem(SESSION_KEY))
        } else if (isValidSlug(q)) {
            safeSession((s) => s.setItem(SESSION_KEY, q))
            return q
        }
    }
    const remembered = safeSession((s) => s.getItem(SESSION_KEY))
    if (remembered && isValidSlug(remembered)) return remembered

    const override = (env.VITE_TENANT_OVERRIDE || '').trim().toLowerCase()
    if (override && isValidSlug(override)) return override

    return slugFromHost(location.hostname, env.VITE_TENANT_ROOT_DOMAIN)
}

/** URL of a school's portal, or null when subdomain tenancy is not configured. */
export function portalUrl(slug, env = import.meta.env) {
    const root = env.VITE_TENANT_ROOT_DOMAIN
    if (!root || !isValidSlug(slug)) return null
    return `${window.location.protocol}//${slug}.${root}`
}

// ── Branding → CSS variables ────────────────────────────────────────────────

function hexToRgb(hex) {
    const m = /^#?([0-9a-f]{6})$/i.exec(hex || '')
    if (!m) return null
    const n = parseInt(m[1], 16)
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255]
}

function mix(rgb, target, amount) {
    return rgb.map((c, i) => Math.round(c + (target[i] - c) * amount))
}

/** Pure: branding colours → CSS custom properties (RGB triplets). */
export function brandingCssVars({ primary_color, secondary_color } = {}) {
    const vars = {}
    const p = hexToRgb(primary_color)
    if (p) {
        vars['--brand-500'] = mix(p, [255, 255, 255], 0.18).join(' ')
        vars['--brand-600'] = p.join(' ')
        vars['--brand-700'] = mix(p, [0, 0, 0], 0.18).join(' ')
    }
    const s = hexToRgb(secondary_color)
    if (s) {
        vars['--accent-400'] = mix(s, [255, 255, 255], 0.2).join(' ')
        vars['--accent-500'] = s.join(' ')
        vars['--accent-600'] = mix(s, [0, 0, 0], 0.15).join(' ')
    }
    return vars
}

export function applyBranding(branding, root = document.documentElement) {
    for (const [k, v] of Object.entries(brandingCssVars(branding))) {
        root.style.setProperty(k, v)
    }
    if (branding?.name) document.title = branding.name
}
