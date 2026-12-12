import { describe, it, expect, beforeEach } from 'vitest'
import { slugFromHost, resolveTenantSlug, brandingCssVars, isValidSlug } from './tenant'

const ROOT = 'scholarpath.in'
const loc = (hostname, search = '') => ({ hostname, search })

describe('slugFromHost', () => {
    it.each([
        ['abc-school.scholarpath.in', 'abc-school'],
        ['ABC-School.scholarpath.in', 'abc-school'],
        ['scholarpath.in', null],
        ['www.scholarpath.in', null],
        ['a.b.scholarpath.in', null],
        ['abc.evil.com', null],
        ['abc.scholarpath.in.evil.com', null],
        ['localhost', null],
    ])('%s → %s', (host, expected) => {
        expect(slugFromHost(host, ROOT)).toBe(expected)
    })

    it('is disabled without a root domain', () => {
        expect(slugFromHost('abc.scholarpath.in', '')).toBeNull()
    })
})

describe('resolveTenantSlug', () => {
    beforeEach(() => sessionStorage.clear())

    it('uses ?school= and remembers it for the tab', () => {
        expect(resolveTenantSlug({ location: loc('localhost', '?school=abc-school'), env: {} })).toBe('abc-school')
        expect(resolveTenantSlug({ location: loc('localhost', ''), env: {} })).toBe('abc-school')
    })

    it('empty ?school= clears the remembered tenant', () => {
        resolveTenantSlug({ location: loc('localhost', '?school=abc-school'), env: {} })
        expect(resolveTenantSlug({ location: loc('localhost', '?school='), env: {} })).toBeNull()
    })

    it('ignores invalid query slugs', () => {
        expect(resolveTenantSlug({ location: loc('localhost', '?school=Bad_Slug!'), env: {} })).toBeNull()
    })

    it('falls back to VITE_TENANT_OVERRIDE', () => {
        expect(resolveTenantSlug({ location: loc('localhost'), env: { VITE_TENANT_OVERRIDE: 'demo-school' } })).toBe('demo-school')
    })

    it('resolves the subdomain', () => {
        expect(resolveTenantSlug({ location: loc('abc-school.scholarpath.in'), env: { VITE_TENANT_ROOT_DOMAIN: ROOT } })).toBe('abc-school')
    })

    it('root domain is B2C (null)', () => {
        expect(resolveTenantSlug({ location: loc('scholarpath.in'), env: { VITE_TENANT_ROOT_DOMAIN: ROOT } })).toBeNull()
    })
})

describe('brandingCssVars', () => {
    it('maps colours to RGB triplets', () => {
        const vars = brandingCssVars({ primary_color: '#112233', secondary_color: '#ff0000' })
        expect(vars['--brand-600']).toBe('17 34 51')
        expect(vars['--accent-500']).toBe('255 0 0')
        expect(vars['--brand-500']).toBeDefined()
        expect(vars['--brand-700']).toBeDefined()
    })

    it('ignores invalid colours (keeps defaults)', () => {
        expect(brandingCssVars({ primary_color: 'red', secondary_color: null })).toEqual({})
    })
})

it('rejects reserved slugs', () => {
    expect(isValidSlug('www')).toBe(false)
    expect(isValidSlug('abc')).toBe(true)
})
