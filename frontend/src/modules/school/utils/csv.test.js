import { describe, it, expect } from 'vitest'
import { toCsv } from './csv'

describe('toCsv formula injection guard', () => {
    it('prefixes formula-trigger characters with a single quote', () => {
        const csv = toCsv(
            ['name', 'roll'],
            [
                ['=HYPERLINK("http://evil")', '101'],
                ['+cmd|test', '102'],
                ['-1+1', '103'],
                ['@SUM(A1)', '104'],
                ['Aarav Patil', '105'],
            ]
        )
        const lines = csv.split('\r\n')
        expect(lines[1]).toBe(`"'=HYPERLINK(""http://evil"")",101`)
        expect(lines[2]).toBe(`'+cmd|test,102`)
        expect(lines[3]).toBe(`'-1+1,103`)
        expect(lines[4]).toBe(`'@SUM(A1),104`)
        expect(lines[5]).toBe(`Aarav Patil,105`)
    })
})
