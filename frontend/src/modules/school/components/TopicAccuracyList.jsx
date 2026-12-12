/** Weak-topic rows with an accuracy bar. Marathi topic names when UI is in Marathi. */
import { useTranslation } from 'react-i18next'

function barColor(acc) {
    if (acc < 40) return 'bg-red-500'
    if (acc < 60) return 'bg-amber-500'
    return 'bg-emerald-500'
}

export function TopicAccuracyList({ topics, compact = false }) {
    const { t, i18n } = useTranslation()
    const mr = i18n.language === 'mr'
    if (!topics?.length) return <p className="text-sm text-surface-500">{t('school.weak.none')}</p>

    return (
        <table className="w-full text-sm">
            <thead className="text-left text-surface-500">
                <tr>
                    <th className="py-2 pr-4 font-medium">{t('school.weak.topic')}</th>
                    <th className="py-2 pr-4 font-medium w-1/2">{t('school.weak.accuracy')}</th>
                    {!compact && <th className="py-2 font-medium text-right">{t('school.weak.questions')}</th>}
                </tr>
            </thead>
            <tbody className="divide-y divide-surface-100">
                {topics.map((tp) => (
                    <tr key={`${tp.topic_id ?? tp.name}`}>
                        <td className="py-2 pr-4 text-surface-900">{(mr && tp.name_mr) || tp.name}</td>
                        <td className="py-2 pr-4">
                            <div className="flex items-center gap-3">
                                <div className="flex-1 h-2.5 rounded-full bg-surface-100 overflow-hidden">
                                    <div className={`h-full ${barColor(tp.accuracy)}`} style={{ width: `${Math.max(tp.accuracy, 2)}%` }} />
                                </div>
                                <span className="w-12 text-right font-semibold tabular-nums text-surface-800">
                                    {Math.round(tp.accuracy)}%
                                </span>
                            </div>
                        </td>
                        {!compact && (
                            <td className="py-2 text-right tabular-nums text-surface-600">{tp.correct}/{tp.total}</td>
                        )}
                    </tr>
                ))}
            </tbody>
        </table>
    )
}
