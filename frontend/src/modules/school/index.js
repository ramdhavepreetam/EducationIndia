export { useTenantStore } from './store/tenantStore'
export { useSchoolStore } from './store/schoolStore'
export { schoolApi } from './api/schoolApi'
export { SchoolGate } from './components/SchoolGate'
export { SchoolBrandMark } from './components/SchoolBrandMark'
export { SchoolStaffRoute } from './components/SchoolStaffRoute'
export { MyAssignmentsCard } from './components/MyAssignmentsCard'
// Pages are lazy-loaded by App.jsx straight from ./pages (same as other modules)
// so they stay out of the entry bundle, which imports this file before first paint.
