import { render, screen } from '@testing-library/react'
import { describe, it, expect, beforeEach } from 'vitest'
import i18n from '@/config/i18n'
import { useTenantStore } from '../store/tenantStore'
import { PinSlips } from './PinSlips'

describe('PinSlips', () => {
    beforeEach(async () => {
        await i18n.changeLanguage('en')
        useTenantStore.setState({ slug: 'demo-school', branding: { name: 'Demo School' }, status: 'ready' })
    })

    it('renders one printable slip per student with roll number, PIN and portal', () => {
        render(<PinSlips credentials={[
            { name: 'Aarav Patil', roll_number: '101', batch: '5-A', pin: '123456' },
            { name: 'सई जाधव', roll_number: '102', batch: '5-A', pin: '654321' },
        ]} />)
        expect(screen.getByText('Aarav Patil')).toBeInTheDocument()
        expect(screen.getByText('सई जाधव')).toBeInTheDocument()
        expect(screen.getByText('123456')).toBeInTheDocument()
        expect(screen.getAllByText(/\?school=demo-school/)).toHaveLength(2)
        expect(document.querySelectorAll('.print-area > div')).toHaveLength(2)
        expect(screen.getByRole('button', { name: 'Print slips' })).toBeInTheDocument()
    })

    it('renders nothing without credentials', () => {
        const { container } = render(<PinSlips credentials={[]} />)
        expect(container).toBeEmptyDOMElement()
    })
})
