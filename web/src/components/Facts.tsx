import type { Handover } from '../api'
import { isIndic, stateLabel } from '../format'

export function Facts({ handover }: { handover: Handover }) {
  const open = handover.ambiguities.filter((item) => item.status === 'unresolved')
  return (
    <div>
      <ul className="facts">
        {handover.categories.map((category) => (
          <li key={category.category} className="fact">
            <div>
              <p className="fact-name">{category.label}</p>
              <p className="fact-state">{stateLabel(category.state)}</p>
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
      {handover.unclassified.length > 0 ? (
        <div className="kept">
          <p className="fact-name">Kept, not classified</p>
          <ul>
            {handover.unclassified.map((segment) => (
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

function emptyCopy(state: string): string {
  if (state === 'unknown') return 'Left unknown.'
  if (state === 'not_recorded') return 'Nothing was said about this.'
  return stateLabel(state)
}
