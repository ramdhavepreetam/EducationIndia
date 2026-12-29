import { motion } from 'framer-motion'
import { Link } from 'react-router-dom'
import { Check, Zap } from 'lucide-react'
import FadeInSection from './FadeInSection'

const PLANS = [
  {
    name: 'Free Starter',
    priceLabel: '₹0',
    periodLabel: 'forever',
    subtitle: 'Try the real exam interface before upgrading',
    badge: null,
    features: [
      'Free MSCE practice paper (up to 3 attempts)',
      'Timed 90-minute exam experience with question palette',
      'Instant score, percentage & grade summary',
      'English & Marathi bilingual interface',
      'Parent account with up to 2 child profiles',
    ],
    cta: 'Get Started Free',
    ctaTo: '/register',
    highlight: false,
  },
  {
    name: 'Season Pass',
    priceLabel: 'One-Time Pass',
    periodLabel: 'per exam season',
    subtitle: 'Full access for your family — no recurring auto-debit',
    badge: 'Most Popular',
    features: [
      'All published MSCE past papers & mock tests (Std 5 & 8)',
      'Unlimited practice attempts during the pass validity',
      'Full topic-wise breakdown & time analysis',
      'Complete wrong-answer review with explanations',
      'Downloadable PDF report cards for parents',
      'Covers up to 2 child profiles under one parent login',
    ],
    cta: 'View Plans & Upgrade',
    ctaTo: '/register',
    highlight: true,
  },
  {
    name: 'Schools & Coaching',
    priceLabel: 'Custom Pilot',
    periodLabel: 'per batch / school',
    subtitle: 'Branded school portal for classrooms & scholarship batches',
    badge: null,
    features: [
      'Branded school subdomain with your logo & colors',
      'Bulk CSV student onboarding & printable roll+PIN slips',
      'Assign papers to entire batches & track completion',
      'Class-wide weak-topic analytics for teachers',
      'Printable weekly progress summaries (EN & Marathi)',
    ],
    cta: 'Start a School Pilot',
    ctaTo: '/register',
    highlight: false,
  },
]

export default function PricingSection() {
  return (
    <section id="pricing" className="py-20 lg:py-28" style={{ background: '#F8FAFC' }}>
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <FadeInSection className="text-center mb-12">
          <div
            className="inline-block text-sm font-semibold px-4 py-1.5 rounded-full mb-4"
            style={{ background: '#EEF2FF', color: '#1B3A6B' }}
          >
            Pricing
          </div>
          <h2 className="text-3xl sm:text-4xl font-extrabold mb-4" style={{ color: '#1B3A6B' }}>
            Simple, Honest Access. No Hidden Renewals.
          </h2>
          <p className="text-gray-500 text-lg max-w-2xl mx-auto">
            Start with our free sample exam. Upgrade with a one-time season pass when your child is ready — see live plan pricing inside your parent account.
          </p>
        </FadeInSection>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 items-start">
          {PLANS.map((plan, i) => (
            <FadeInSection key={plan.name} delay={i * 0.1}>
              <motion.div
                whileHover={{ y: -4 }}
                transition={{ duration: 0.2 }}
                className="relative rounded-3xl p-7 h-full flex flex-col"
                style={
                  plan.highlight
                    ? {
                        background: 'linear-gradient(135deg, #1B3A6B 0%, #2351A0 100%)',
                        boxShadow: '0 20px 48px rgba(27,58,107,0.3)',
                      }
                    : {
                        background: 'white',
                        border: '1px solid #E5E7EB',
                        boxShadow: '0 2px 8px rgba(0,0,0,0.06)',
                      }
                }
              >
                {plan.badge && (
                  <div
                    className="absolute -top-3 left-1/2 -translate-x-1/2 flex items-center gap-1.5 px-4 py-1 rounded-full text-xs font-bold text-white shadow-lg"
                    style={{ background: '#FF6B35' }}
                  >
                    <Zap className="w-3 h-3" />
                    {plan.badge}
                  </div>
                )}

                <div className="mb-6">
                  <div
                    className="text-sm font-semibold mb-2"
                    style={{ color: plan.highlight ? '#93C5FD' : '#9CA3AF' }}
                  >
                    {plan.name.toUpperCase()}
                  </div>
                  <div className="flex items-baseline gap-2 flex-wrap">
                    <span
                      className="text-3xl font-extrabold"
                      style={{ color: plan.highlight ? 'white' : '#1B3A6B' }}
                    >
                      {plan.priceLabel}
                    </span>
                    <span
                      className="text-xs font-medium"
                      style={{ color: plan.highlight ? '#93C5FD' : '#6B7280' }}
                    >
                      {plan.periodLabel}
                    </span>
                  </div>
                  <p
                    className="text-xs mt-2"
                    style={{ color: plan.highlight ? '#CBD5E1' : '#6B7280' }}
                  >
                    {plan.subtitle}
                  </p>
                </div>

                <ul className="space-y-3 mb-8 flex-1">
                  {plan.features.map((f) => (
                    <li key={f} className="flex items-start gap-2.5 text-sm">
                      <Check
                        className="w-4 h-4 flex-shrink-0 mt-0.5"
                        style={{ color: '#10B981' }}
                      />
                      <span style={{ color: plan.highlight ? '#E2E8F0' : '#374151' }}>
                        {f}
                      </span>
                    </li>
                  ))}
                </ul>

                <Link
                  to={plan.ctaTo}
                  className="block text-center py-3.5 rounded-xl text-sm font-bold transition-all cursor-pointer hover:opacity-90"
                  style={
                    plan.highlight
                      ? { background: '#FF6B35', color: 'white' }
                      : plan.name === 'Free Starter'
                      ? { border: '2px solid #1B3A6B', color: '#1B3A6B' }
                      : { background: '#1B3A6B', color: 'white' }
                  }
                >
                  {plan.cta}
                </Link>
              </motion.div>
            </FadeInSection>
          ))}
        </div>

        <FadeInSection delay={0.3}>
          <p className="text-center text-sm text-gray-400 mt-8">
            No credit card required to start free. Secure one-time UPI / card checkout powered by Razorpay.
          </p>
        </FadeInSection>
      </div>
    </section>
  )
}
