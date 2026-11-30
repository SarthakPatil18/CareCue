import { ChromaticImage } from '@/components/ui/chromatic-image'

export function ProductPreview() {
  return (
    <section className="product-preview" aria-labelledby="desk-preview-title">
      <p id="desk-preview-title" className="product-kicker">
        The handover desk
      </p>
      <ChromaticImage
        src="/saathnote-desk.png"
        alt="SaathNote desk for fictional patient Ramesh kaka, ready to record a handover, with his latest confirmed notes on fluids and mobility."
        backgroundColor="#F7F4ED"
        className="product-frame bg-[#F7F4ED]"
      />
    </section>
  )
}
