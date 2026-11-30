const TILES = [
  { style: { top: '9%', left: '5%' }, size: 112, rot: -8, dx: '8px', dy: '12px', duration: '18s', fade: false },
  { style: { top: '16%', left: '18%' }, size: 72, rot: 6, dx: '-6px', dy: '8px', duration: '22s', fade: true },
  { style: { top: '7%', right: '16%' }, size: 96, rot: 4, dx: '4px', dy: '10px', duration: '20s', fade: false },
  { style: { top: '20%', right: '5%' }, size: 128, rot: -6, dx: '-8px', dy: '6px', duration: '24s', fade: false },
  { style: { top: '46%', left: '3%' }, size: 104, rot: 7, dx: '6px', dy: '-8px', duration: '21s', fade: false },
  { style: { top: '58%', right: '7%' }, size: 88, rot: -4, dx: '-5px', dy: '9px', duration: '19s', fade: false },
  { style: { bottom: '18%', left: '12%' }, size: 80, rot: 5, dx: '7px', dy: '-6px', duration: '23s', fade: true },
  { style: { bottom: '14%', right: '18%' }, size: 116, rot: -7, dx: '-6px', dy: '-8px', duration: '17s', fade: false },
] as const

export function Tiles() {
  return (
    <div className="tiles" aria-hidden="true">
      {TILES.map((tile, index) => (
        <div
          key={index}
          className={tile.fade ? 'tile tile-fade' : 'tile'}
          style={{
            ...tile.style,
            width: tile.size,
            height: Math.round(tile.size * 1.18),
            ['--rot' as string]: `${tile.rot}deg`,
            ['--dx' as string]: tile.dx,
            ['--dy' as string]: tile.dy,
            animationDuration: tile.duration,
            animationDelay: `${index * -1.7}s`,
          }}
        >
          <TileArt index={index} />
        </div>
      ))}
    </div>
  )
}

function TileArt({ index }: { index: number }) {
  if (index % 4 === 0) {
    return (
      <svg viewBox="0 0 120 140" className="tile-art">
        <rect width="120" height="140" fill="#4A87D6" />
        <circle cx="78" cy="48" r="22" fill="#F7F4ED" />
        <rect x="18" y="86" width="64" height="8" rx="4" fill="#E3C0BD" />
      </svg>
    )
  }
  if (index % 4 === 1) {
    return (
      <svg viewBox="0 0 120 140" className="tile-art">
        <rect width="120" height="140" fill="#D4A7D7" />
        <rect x="22" y="28" width="76" height="52" rx="8" fill="#F7F4ED" />
        <path d="M30 100h60" stroke="#000" strokeWidth="3" />
      </svg>
    )
  }
  if (index % 4 === 2) {
    return (
      <svg viewBox="0 0 120 140" className="tile-art">
        <rect width="120" height="140" fill="#E3C0BD" />
        <rect x="16" y="20" width="40" height="100" rx="20" fill="#B7B39B" />
        <circle cx="82" cy="54" r="18" fill="#4A87D6" />
      </svg>
    )
  }
  return (
    <svg viewBox="0 0 120 140" className="tile-art">
      <rect width="120" height="140" fill="#B7B39B" />
      <path d="M20 96c18-28 34-28 52 0 10 16 22 18 32 8" fill="none" stroke="#000" strokeWidth="4" />
      <rect x="24" y="28" width="36" height="36" rx="18" fill="#F7F4ED" />
    </svg>
  )
}
