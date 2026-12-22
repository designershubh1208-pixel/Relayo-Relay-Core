export function PipelinePreview() {
  return (
    <figure className="engine-figure">
      <svg viewBox="0 -35 600 500" role="img" aria-labelledby="engine-art-title" className="engine-art">
        <title id="engine-art-title">An exploded illustration of the Relay Core processing layers</title>
        <defs>
          <linearGradient id="plate-top" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#ffffff" /><stop offset=".55" stopColor="#e9edf0" /><stop offset="1" stopColor="#c5cfd5" />
          </linearGradient>
          <linearGradient id="plate-left" x1="0" y1="0" x2="1" y2="1">
            <stop stopColor="#d6dde1" /><stop offset="1" stopColor="#a2afb7" />
          </linearGradient>
          <linearGradient id="plate-right" x1="0" y1="0" x2="0" y2="1">
            <stop stopColor="#adbcc5" /><stop offset="1" stopColor="#7f919c" />
          </linearGradient>
          <linearGradient id="core-top" x1="0" y1="0" x2="1" y2="1">
            <stop stopColor="#718d9e" /><stop offset="1" stopColor="#365b72" />
          </linearGradient>
          <pattern id="etch" width="13" height="13" patternUnits="userSpaceOnUse">
            <path d="M0 0H13 M0 0V13" stroke="#82959f" strokeOpacity=".28" strokeWidth=".65" />
          </pattern>
          <filter id="art-shadow" x="-40%" y="-80%" width="180%" height="260%"><feGaussianBlur stdDeviation="15" /></filter>
          <g id="plate">
            <path d="M91 77 L289 161 Q300 166 311 161 L509 77 L509 91 L311 176 Q300 181 289 176 L91 91Z" fill="url(#plate-left)" />
            <path d="M300 166 L509 77 L509 91 L311 176 Q306 179 300 179Z" fill="url(#plate-right)" />
            <path d="M91 69 L289 -14 Q300 -19 311 -14 L509 69 Q521 74 509 80 L311 164 Q300 169 289 164 L91 80 Q79 74 91 69Z" fill="url(#plate-top)" stroke="#aebbc3" strokeWidth="1" />
            <g transform="matrix(1 .42 -1 .42 300 -17)">
              <rect x="12" y="12" width="184" height="184" rx="9" fill="url(#etch)" stroke="#aebcc4" strokeWidth="1" />
            </g>
            <path d="M102 82 L289 162 Q300 167 311 162 L498 82" stroke="#fff" strokeOpacity=".8" fill="none" />
          </g>
        </defs>
        <ellipse cx="305" cy="407" rx="189" ry="21" fill="#657682" opacity=".21" filter="url(#art-shadow)" />
        <g className="art-layer layer-bottom"><use href="#plate" y="246" /></g>
        <g className="art-layer layer-middle"><use href="#plate" y="168" />
          <g transform="matrix(1 .42 -1 .42 300 151)" fill="none" stroke="#668393" strokeWidth="2">
            <path d="M32 52 H74 V92 H130 V151 H177 M35 140 H65 V115 H104 M110 33 V62 H166 V103 H183" />
            {[[32,52],[177,151],[35,140],[110,33],[183,103]].map(([x,y]) => <circle key={x} cx={x} cy={y} r="4" fill="#628091" stroke="#dce5e9" />)}
          </g>
        </g>
        <g className="art-layer layer-upper"><use href="#plate" y="90" />
          <g transform="matrix(1 .42 -1 .42 300 73)" fill="none" stroke="#708995" strokeWidth="2">
            <path d="M24 50 H62 V76 H86 M24 110 H65 V101 H86 M120 120 V176 M133 98 H175 V145 M110 68 V30 H158" />
          </g>
        </g>
        <g className="art-layer layer-top"><use href="#plate" y="12" />
          <g transform="translate(0 -3)">
            <path d="M222 87 L300 120 L378 87 L378 103 L300 137 L222 104Z" fill="#8297a4" />
            <path d="M300 120 L378 87 L378 103 L300 137Z" fill="#527084" />
            <path d="M222 87 L300 54 L378 87 L300 120Z" fill="url(#core-top)" stroke="#607c8b" />
            <path d="M237 87 L300 60 L363 87 L300 114Z" fill="none" stroke="#a8bac4" strokeOpacity=".75" />
            <path d="M258 87 L300 69 L342 87 L300 105Z" fill="none" stroke="#a8bac4" strokeOpacity=".55" />
            <path d="M278 87 L300 78 L322 87 L300 96Z" fill="#b7c7d0" opacity=".8" />
          </g>
        </g>
      </svg>
      <figcaption><span>Fig. 01</span> &nbsp; / &nbsp; Relay Core architecture</figcaption>
    </figure>
  );
}
