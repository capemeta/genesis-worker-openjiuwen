import { useId } from 'react';
import type { DesignArtworkKind } from './designCases';

export function DesignArtwork({ kind }: { kind: DesignArtworkKind }) {
  const uid = useId();
  const id = (name: string) => `${uid}-${name}`;

  switch (kind) {
    case 'commercial':
      return (
        <svg
          className="design-card__art"
          viewBox="0 0 240 150"
          preserveAspectRatio="xMidYMid slice"
          aria-hidden="true"
        >
          <defs>
            <linearGradient id={id('bg')} x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stopColor="#0f172a" />
              <stop offset="55%" stopColor="#1e293b" />
              <stop offset="100%" stopColor="#312e81" />
            </linearGradient>
            <radialGradient id={id('glow')} cx="52%" cy="46%" r="48%">
              <stop offset="0%" stopColor="#fbbf24" stopOpacity="0.45" />
              <stop offset="55%" stopColor="#60a5fa" stopOpacity="0.18" />
              <stop offset="100%" stopColor="#0f172a" stopOpacity="0" />
            </radialGradient>
            <linearGradient id={id('glass')} x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stopColor="#ffffff" stopOpacity="0.92" />
              <stop offset="48%" stopColor="#cbd5e1" stopOpacity="0.42" />
              <stop offset="100%" stopColor="#93c5fd" stopOpacity="0.65" />
            </linearGradient>
            <linearGradient id={id('stage')} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#334155" />
              <stop offset="100%" stopColor="#0f172a" />
            </linearGradient>
          </defs>
          <rect width="240" height="150" fill={`url(#${id('bg')})`} />
          <rect width="240" height="150" fill={`url(#${id('glow')})`} />
          <ellipse
            cx="122"
            cy="72"
            rx="76"
            ry="34"
            fill="none"
            stroke="#93c5fd"
            strokeOpacity="0.24"
            strokeWidth="1.2"
            transform="rotate(-14 122 72)"
          />
          <ellipse
            cx="122"
            cy="72"
            rx="56"
            ry="22"
            fill="none"
            stroke="#fde68a"
            strokeOpacity="0.3"
            strokeWidth="1"
            transform="rotate(12 122 72)"
          />
          <ellipse
            cx="120"
            cy="118"
            rx="64"
            ry="13"
            fill={`url(#${id('stage')})`}
            stroke="#64748b"
            strokeOpacity="0.35"
          />
          <ellipse cx="120" cy="116" rx="46" ry="7" fill="#fbbf24" fillOpacity="0.16" />
          <path
            d="M90 88 C90 50, 150 50, 150 88"
            fill="none"
            stroke={`url(#${id('glass')})`}
            strokeWidth="7.5"
            strokeLinecap="round"
          />
          <rect
            x="82"
            y="76"
            width="18"
            height="32"
            rx="9"
            fill={`url(#${id('glass')})`}
            stroke="#ffffff"
            strokeOpacity="0.6"
            strokeWidth="1"
          />
          <rect
            x="140"
            y="76"
            width="18"
            height="32"
            rx="9"
            fill={`url(#${id('glass')})`}
            stroke="#ffffff"
            strokeOpacity="0.6"
            strokeWidth="1"
          />
          <circle cx="72" cy="46" r="2.2" fill="#fde68a" opacity="0.8" />
          <circle cx="174" cy="42" r="3" fill="#93c5fd" opacity="0.65" />
          <circle cx="184" cy="96" r="1.8" fill="#ffffff" opacity="0.6" />
          <circle cx="58" cy="98" r="2.5" fill="#fbbf24" opacity="0.5" />
        </svg>
      );

    case 'anime':
      return (
        <svg
          className="design-card__art"
          viewBox="0 0 240 150"
          preserveAspectRatio="xMidYMid slice"
          aria-hidden="true"
        >
          <defs>
            <linearGradient id={id('sky')} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#3b5bdb" />
              <stop offset="46%" stopColor="#f59e8b" />
              <stop offset="82%" stopColor="#fde68a" />
              <stop offset="100%" stopColor="#fff7ed" />
            </linearGradient>
            <linearGradient id={id('sea')} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#fb923c" stopOpacity="0.6" />
              <stop offset="45%" stopColor="#334155" stopOpacity="0.88" />
              <stop offset="100%" stopColor="#1e293b" />
            </linearGradient>
            <radialGradient id={id('sun')} cx="68%" cy="62%" r="36%">
              <stop offset="0%" stopColor="#ffffff" stopOpacity="0.96" />
              <stop offset="35%" stopColor="#fde047" stopOpacity="0.7" />
              <stop offset="100%" stopColor="#fb923c" stopOpacity="0" />
            </radialGradient>
          </defs>
          <rect width="240" height="150" fill={`url(#${id('sky')})`} />
          <rect width="240" height="150" fill={`url(#${id('sun')})`} />
          <path
            d="M-10 76 Q18 52 46 66 Q72 44 104 62 Q126 54 148 76 Z"
            fill="#fff7ed"
            fillOpacity="0.82"
          />
          <path
            d="M132 58 Q156 36 184 48 Q210 34 248 56 L248 78 L132 78 Z"
            fill="#fed7aa"
            fillOpacity="0.72"
          />
          <circle cx="164" cy="90" r="16" fill="#fffbeb" opacity="0.95" />
          <rect x="0" y="94" width="240" height="56" fill={`url(#${id('sea')})`} />
          <g stroke="#fde68a" strokeLinecap="round" opacity="0.8">
            <line x1="146" y1="101" x2="182" y2="101" strokeWidth="2" />
            <line x1="152" y1="108" x2="176" y2="108" strokeWidth="1.6" />
            <line x1="158" y1="115" x2="170" y2="115" strokeWidth="1.3" />
          </g>
          <path d="M0 150 L0 108 Q46 96 96 122 L124 150 Z" fill="#1e293b" />
          <line x1="66" y1="74" x2="66" y2="114" stroke="#1e293b" strokeWidth="2.4" />
          <path d="M66 76 L76 76" stroke="#1e293b" strokeWidth="2" />
          <circle cx="76" cy="79" r="5" fill="#fef08a" opacity="0.95" />
          <circle cx="76" cy="79" r="11" fill="#fde047" opacity="0.28" />
          <circle cx="48" cy="96" r="5" fill="#0f172a" />
          <path d="M41 116 L44 101 L52 101 L55 116 Z" fill="#0f172a" />
          <path
            d="M44 102 Q58 99 66 105"
            fill="none"
            stroke="#f59e0b"
            strokeWidth="3"
            strokeLinecap="round"
          />
        </svg>
      );

    case 'guofeng':
      return (
        <svg
          className="design-card__art"
          viewBox="0 0 240 150"
          preserveAspectRatio="xMidYMid slice"
          aria-hidden="true"
        >
          <defs>
            <linearGradient id={id('paper')} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#ecfdf5" />
              <stop offset="48%" stopColor="#f5f3e7" />
              <stop offset="100%" stopColor="#e0f2fe" />
            </linearGradient>
            <linearGradient id={id('mt1')} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#0f766e" />
              <stop offset="100%" stopColor="#134e4a" stopOpacity="0.85" />
            </linearGradient>
            <linearGradient id={id('mt2')} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#2dd4bf" stopOpacity="0.72" />
              <stop offset="100%" stopColor="#0d9488" stopOpacity="0.25" />
            </linearGradient>
          </defs>
          <rect width="240" height="150" fill={`url(#${id('paper')})`} />
          <circle cx="176" cy="40" r="15" fill="#e11d48" fillOpacity="0.82" />
          <circle cx="176" cy="40" r="22" fill="#fb7185" fillOpacity="0.16" />
          <path
            d="M-10 108 Q42 52 94 86 Q142 40 194 78 Q220 62 250 96 L250 150 L-10 150 Z"
            fill={`url(#${id('mt2')})`}
          />
          <path
            d="M0 98 Q64 84 128 96 Q188 106 240 90 L240 116 L0 116 Z"
            fill="#ffffff"
            fillOpacity="0.58"
          />
          <path
            d="M-10 150 L-10 102 Q36 74 86 114 Q142 136 196 102 Q222 86 250 114 L250 150 Z"
            fill={`url(#${id('mt1')})`}
          />
          <path
            d="M104 124 Q122 130 142 124 L137 127 L109 127 Z"
            fill="#0f172a"
            opacity="0.85"
          />
          <circle cx="136" cy="120" r="2.2" fill="#f59e0b" />
          <path
            d="M84 44 Q90 38 96 44 Q102 38 108 44"
            fill="none"
            stroke="#134e4a"
            strokeWidth="1.6"
            strokeLinecap="round"
          />
          <path
            d="M116 56 Q120 52 124 56 Q128 52 132 56"
            fill="none"
            stroke="#134e4a"
            strokeWidth="1.3"
            strokeLinecap="round"
          />
        </svg>
      );

    case 'scifi':
    default:
      return (
        <svg
          className="design-card__art"
          viewBox="0 0 240 150"
          preserveAspectRatio="xMidYMid slice"
          aria-hidden="true"
        >
          <defs>
            <linearGradient id={id('bg')} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#020617" />
              <stop offset="55%" stopColor="#0f172a" />
              <stop offset="100%" stopColor="#1e3a8a" />
            </linearGradient>
            <radialGradient id={id('planet')} cx="50%" cy="60%" r="48%">
              <stop offset="0%" stopColor="#38bdf8" stopOpacity="0.52" />
              <stop offset="60%" stopColor="#2563eb" stopOpacity="0.22" />
              <stop offset="100%" stopColor="#020617" stopOpacity="0" />
            </radialGradient>
          </defs>
          <rect width="240" height="150" fill={`url(#${id('bg')})`} />
          <rect width="240" height="150" fill={`url(#${id('planet')})`} />
          <g fill="#e0f2fe" opacity="0.75">
            <circle cx="32" cy="24" r="1.2" />
            <circle cx="66" cy="36" r="0.9" />
            <circle cx="196" cy="28" r="1.3" />
            <circle cx="214" cy="54" r="1" />
            <circle cx="144" cy="20" r="1.1" />
          </g>
          <circle
            cx="132"
            cy="84"
            r="38"
            fill="#0f172a"
            stroke="#38bdf8"
            strokeOpacity="0.55"
            strokeWidth="1.4"
          />
          <path
            d="M98 70 A38 38 0 0 1 166 70"
            fill="none"
            stroke="#7dd3fc"
            strokeWidth="2.2"
            strokeOpacity="0.85"
          />
          <ellipse
            cx="132"
            cy="86"
            rx="78"
            ry="16"
            fill="none"
            stroke="#38bdf8"
            strokeWidth="1.5"
            strokeOpacity="0.75"
            transform="rotate(-14 132 86)"
          />
          <path
            d="M0 150 L0 112 L52 104 L98 124 L164 134 L240 118 L240 150 Z"
            fill="#020617"
          />
          <circle cx="52" cy="94" r="3.6" fill="#e0f2fe" />
          <path
            d="M47 109 L49 98 L55 98 L57 109 Z"
            fill="#0f172a"
            stroke="#38bdf8"
            strokeOpacity="0.7"
            strokeWidth="0.9"
          />
          <rect x="0" y="0" width="240" height="8" fill="#020617" fillOpacity="0.55" />
          <rect x="0" y="142" width="240" height="8" fill="#020617" fillOpacity="0.55" />
        </svg>
      );
  }
}
