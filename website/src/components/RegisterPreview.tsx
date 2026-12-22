export function RegisterPreview() {
  return (
    <aside className="register-preview" aria-label="Relayo workspace illustration">
      <div className="register-art">
        <svg viewBox="0 0 400 570" preserveAspectRatio="xMidYMid slice" role="img" aria-label="Illustrative Relayo Control Plane on two screens">
          <defs>
            <linearGradient id="panel-wash" x1="0" y1="0" x2="1" y2="1"><stop stopColor="#ededea" /><stop offset="1" stopColor="#e6e6e3" /></linearGradient>
            <linearGradient id="laptop-base" x1="0" y1="0" x2="0" y2="1"><stop stopColor="#fcfcf9" /><stop offset="1" stopColor="#dfdfdc" /></linearGradient>
            <filter id="screen-shadow" x="-35%" y="-35%" width="180%" height="190%"><feGaussianBlur stdDeviation="12" /></filter>
          </defs>
          <rect width="400" height="570" fill="url(#panel-wash)" />
          <path d="M0 0H95C72 31 21 55 13 94S50 139 0 164Z M400 493C345 466 330 509 292 522S238 554 247 570H400Z" fill="#d9d9d6" />
          <ellipse cx="225" cy="402" rx="168" ry="28" fill="#9a9a97" opacity=".22" filter="url(#screen-shadow)" />
          <g transform="translate(193 99) rotate(15 110 120)">
            <rect x="16" y="35" width="183" height="211" rx="8" fill="#c7c7c4" />
            <rect x="13" y="30" width="183" height="211" rx="8" fill="#fff" stroke="#e9e9e6" />
            <rect x="23" y="42" width="163" height="13" rx="3" fill="#f4f4f1" />
            <text x="30" y="51" fontSize="5" fill="#6b6b68">Relayo / Workspace</text>
            <text x="26" y="75" fontSize="9" fontWeight="700" fill="#484845">Worker overview</text>
            {[0,1,2,3,4].map(i => <g key={i}><rect x="26" y={86+i*22} width="154" height="17" rx="3" fill="#f5f5f2" /><circle cx="34" cy={94+i*22} r="2.5" fill="#7b7b78" /><rect x="41" y={91+i*22} width={55+i*5} height="3" rx="1.5" fill="#c1c1be" /><rect x="142" y={91+i*22} width="30" height="5" rx="2.5" fill="#e0e0dd" /></g>)}
          </g>
          <g transform="translate(-17 78) rotate(-13 157 156)">
            <rect x="21" y="30" width="302" height="211" rx="10" fill="#ccccc9" opacity=".65" />
            <rect x="18" y="25" width="302" height="211" rx="10" fill="#fff" stroke="#e4e4e1" strokeWidth="2" />
            <rect x="28" y="37" width="282" height="185" rx="4" fill="#fafaf7" />
            <rect x="28" y="37" width="282" height="18" rx="4" fill="#f2f2ef" />
            {[0,1,2].map(i => <circle key={i} cx={36+i*6} cy="46" r="1.7" fill="#b6b6b3" />)}
            <rect x="54" y="42" width="134" height="6" rx="3" fill="#fff" />
            <rect x="28" y="55" width="45" height="167" fill="#f0f0ed" />
            <text x="34" y="68" fontSize="7" fontWeight="700" fill="#696966">Relayo</text>
            {[0,1,2,3,4].map(i => <rect key={i} x="34" y={79+i*12} width={i === 1 ? 33 : 25} height="3" rx="1.5" fill={i === 1 ? "#848481" : "#c6c6c3"} />)}
            <text x="84" y="72" fontSize="11" fontWeight="700" fill="#484845">Workspace overview</text>
            <text x="84" y="84" fontSize="5.5" fill="#858582">Job activity and worker status</text>
            {["Jobs","Workers","Schedules"].map((label,i) => <g key={label}><rect x={84+i*72} y="94" width="65" height="36" rx="4" fill="#fff" stroke="#e7e7e4" /><text x={90+i*72} y="105" fontSize="5.5" fill="#838380">{label}</text><rect x={90+i*72} y="111" width={18+i*4} height="7" rx="2" fill="#a2a29f" /></g>)}
            <rect x="84" y="140" width="210" height="69" rx="4" fill="#fff" stroke="#e7e7e4" />
            <text x="92" y="151" fontSize="6.5" fontWeight="700" fill="#5d5d5a">Recent jobs</text>
            {[0,1,2].map(i => <g key={i}><path d={`M92 ${158+i*14} H286`} stroke="#ebebe8" /><rect x="93" y={162+i*14} width={55+i*8} height="3" rx="1.5" fill="#cacac7" /><rect x="242" y={160+i*14} width="36" height="7" rx="3.5" fill="#e6e6e3" /></g>)}
            <path d="M18 236 H320 L356 292 Q358 299 348 302 H-10 Q-17 300 -13 294Z" fill="url(#laptop-base)" stroke="#dededb" />
            <path d="M18 236 H320 L356 292 L-13 294Z" fill="#fafaf7" />
            {Array.from({length: 5}, (_,r) => <g key={r}>{Array.from({length: 13}, (_,c) => <path key={c} d={`M${24+c*22-r*3} ${242+r*6} h17 l2 4 h-21Z`} fill="#e7e7e4" stroke="#fff" strokeWidth=".8" />)}</g>)}
            <path d="M119 275 H207 L213 288 H112Z" fill="#ededea" stroke="#e0e0dd" />
          </g>
        </svg>
      </div>
      <div className="register-preview-caption">
        <span className="preview-caption-mark">R</span>
        <div><strong>Relayo Control Plane</strong><p>One view of jobs, workers, and schedules.</p></div>
      </div>
    </aside>
  );
}
