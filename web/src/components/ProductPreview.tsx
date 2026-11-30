export function ProductPreview() {
  return (
    <section className="product-preview" aria-labelledby="desk-preview-title">
      <div className="preview-heading">
        <p id="desk-preview-title" className="product-kicker">
          The handover desk
        </p>
        <p className="preview-caption">
          Ramesh kaka’s evening shift, with the record button beside his last confirmed notes.
        </p>
      </div>
      <img
        className="product-frame"
        src="/saathnote-desk.png"
        alt="SaathNote desk for fictional patient Ramesh kaka, ready to record a handover, with his latest confirmed notes on fluids and mobility."
      />
    </section>
  )
}
