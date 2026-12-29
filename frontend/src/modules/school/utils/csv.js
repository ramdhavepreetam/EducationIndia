/** Tiny CSV helpers for templates and credential downloads (no dependency). */

function escapeCell(v) {
    let s = v == null ? '' : String(v)
    // Neutralize CSV formula injection in spreadsheet apps (Excel/Calc/Sheets).
    if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`
    return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
}

export function toCsv(header, rows) {
    return [header, ...rows].map((r) => r.map(escapeCell).join(',')).join('\r\n')
}

export function downloadCsv(filename, header, rows) {
    // BOM so Excel opens Marathi names correctly.
    const blob = new Blob(['﻿' + toCsv(header, rows)], { type: 'text/csv;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export const STUDENT_TEMPLATE_HEADER = ['name', 'std', 'roll_number', 'batch', 'parent_phone']
export const STUDENT_TEMPLATE_ROWS = [
    ['Aarav Patil', '5', '101', '5-A', '9876543210'],
    ['सई जाधव', '5', '102', '5-A', ''],
    ['Riya Shinde', '8', '201', '8-B', ''],
]
