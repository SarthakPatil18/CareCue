import type { Handover } from '../api'
import { isIndic, stateLabel } from '../format'

const CLARIFY_REASONS = new Set([
  'question_not_recorded',
  'instruction_not_recorded',
  'conditional_not_recorded',
  'clinical_language_not_interpreted',
])

export function Facts({
  handover,
  freshCategories,
}: {
  handover: Handover
  freshCategories?: ReadonlySet<string>
}) {
  const open = handover.ambiguities.filter((item) => item.status === 'unresolved')
  const needsClarification = handover.unclassified.filter((item) => CLARIFY_REASONS.has(item.reason))
  const unclassified = handover.unclassified.filter((item) => !CLARIFY_REASONS.has(item.reason))
  return (
    <div>
      <ul className="facts">
        {handover.categories.map((category) => (
          <li
            key={category.category}
            className={freshCategories?.has(category.category) ? 'fact fact-fresh' : 'fact'}
          >
            <div>
              <p className="fact-name">{category.label}</p>
              <p className="fact-state">
                {stateLabel(category.state)}
                {freshCategories?.has(category.category) ? <span className="fresh-mark"> Updated</span> : null}
              </p>
            </div>
            <div className="fact-body">
              {category.observations.length > 0 ? (
                category.observations.map((observation) => (
                  <p
                    key={observation.id}
                    className={isIndic(observation.source_wording) ? 'text-indic' : undefined}
                  >
                    {observation.source_wording}
                    {observation.quantity_text &&
                    !observation.source_wording.toLowerCase().includes(observation.quantity_text.toLowerCase()) ? (
                      <span className="qty"> · {observation.quantity_text}</span>
                    ) : null}
                    {observation.detail_status === 'unknown' ? <span className="qty"> · unknown</span> : null}
                  </p>
                ))
              ) : (
                <p className="fact-empty">{emptyCopy(category.state)}</p>
              )}
            </div>
          </li>
        ))}
      </ul>
      {needsClarification.length > 0 ? (
        <div className="kept">
          <p className="fact-name">Needs clarification</p>
          <ul>
            {needsClarification.map((segment) => (
              <li key={segment.id} className={isIndic(segment.source_wording) ? 'text-indic' : undefined}>
                {segment.source_wording}
                <span className="qty"> · {reasonLabel(segment.reason)}</span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {unclassified.length > 0 ? (
        <div className="kept">
          <p className="fact-name">Unclassified</p>
          <ul>
            {unclassified.map((segment) => (
              <li key={segment.id} className={isIndic(segment.source_wording) ? 'text-indic' : undefined}>
                {segment.source_wording}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {open.length > 0 ? (
        <div className="kept">
          <p className="fact-name">Still open</p>
          <ul>
            {open.map((item) => (
              <li key={item.id}>{item.description}</li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  )
}

function reasonLabel(reason: string): string {
  if (reason === 'question_not_recorded') return 'Question, not recorded'
  if (reason === 'instruction_not_recorded') return 'Instruction, not recorded'
  if (reason === 'conditional_not_recorded') return 'Conditional, not recorded'
  if (reason === 'clinical_language_not_interpreted') return 'Clinical wording, not interpreted'
  return 'Needs a clearer phrase'
}

function emptyCopy(state: string): string {
  if (state === 'unknown') return 'Left unknown.'
  if (state === 'not_recorded') return 'Nothing was said about this.'
  return stateLabel(state)
}
