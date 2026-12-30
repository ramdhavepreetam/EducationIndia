import { describe, it, expect } from 'vitest'
import en from './en.json'
import mr from './mr.json'

function flatten(obj, prefix = '') {
    const out = {}
    for (const [key, value] of Object.entries(obj)) {
        const nextKey = prefix ? `${prefix}.${key}` : key
        if (value && typeof value === 'object' && !Array.isArray(value)) {
            Object.assign(out, flatten(value, nextKey))
        } else {
            out[nextKey] = value
        }
    }
    return out
}

function extractPlaceholders(str) {
    if (typeof str !== 'string') return []
    return [...str.matchAll(/\{\{\s*([^}\s]+)\s*\}\}/g)]
        .map((match) => match[1])
        .sort()
}

describe('i18n locale parity (en.json vs mr.json)', () => {
    const enFlat = flatten(en)
    const mrFlat = flatten(mr)
    const enKeys = Object.keys(enFlat).sort()
    const mrKeys = Object.keys(mrFlat).sort()

    it('has 100% identical flattened key sets in en.json and mr.json', () => {
        const missingInMr = enKeys.filter((k) => !(k in mrFlat))
        const extraInMr = mrKeys.filter((k) => !(k in enFlat))

        expect(missingInMr).toEqual([])
        expect(extraInMr).toEqual([])
        expect(mrKeys).toEqual(enKeys)
    })

    it('has no empty string values in en.json or mr.json', () => {
        const emptyEn = enKeys.filter(
            (k) => typeof enFlat[k] !== 'string' || enFlat[k].trim().length === 0
        )
        const emptyMr = mrKeys.filter(
            (k) => typeof mrFlat[k] !== 'string' || mrFlat[k].trim().length === 0
        )

        expect(emptyEn).toEqual([])
        expect(emptyMr).toEqual([])
    })

    it('matches every {{var}} placeholder identically between en.json and mr.json', () => {
        const mismatches = []
        for (const key of enKeys) {
            const enVars = extractPlaceholders(enFlat[key])
            const mrVars = extractPlaceholders(mrFlat[key])
            if (JSON.stringify(enVars) !== JSON.stringify(mrVars)) {
                mismatches.push({ key, enVars, mrVars })
            }
        }

        expect(mismatches).toEqual([])
    })
})
