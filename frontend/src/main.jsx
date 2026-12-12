import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import '@/config/i18n'
import '@/index.css'
import App from '@/App'
import { useTenantStore } from '@/modules/school'

// ADR-015: resolve the school portal + apply its branding before first paint,
// so a school never sees a flash of ScholarPath colours. B2C (no tenant) skips
// the network call entirely.
useTenantStore.getState().init().finally(() => {
    ReactDOM.createRoot(document.getElementById('root')).render(
        <React.StrictMode>
            <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
                <App />
            </BrowserRouter>
        </React.StrictMode>
    )
})
