interface BrandLogoProps {
  compact?: boolean;
  size?: 'sm' | 'md' | 'lg';
}

export function BrandLogo({ compact = false, size = 'md' }: BrandLogoProps) {
  const iconSize = size === 'lg' ? 44 : size === 'sm' ? 28 : 34;

  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: compact ? 'center' : 'flex-start',
        gap: size === 'lg' ? '14px' : '10px',
        minWidth: 0,
      }}
      aria-label="ACCESSTWIN 2.0 — Identity Security Intelligence"
    >
      <svg
        width={iconSize}
        height={iconSize}
        viewBox="0 0 42 40"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
        style={{ flexShrink: 0 }}
      >
        {/* Left solid geometric form (#C6F65C) */}
        <path
          d="M15.4 6.2C16.2 4.5 17.6 4 19.6 4H22.2L11.6 27.5H20.0L16.6 36H3.2C2.2 36 1.7 35.1 2.2 34.1L15.4 6.2Z"
          fill="#C6F65C"
        />
        {/* Right solid geometric form (#38BDF8) */}
        <path
          d="M24.2 4.2C25.2 4.0 26.1 4.6 26.6 5.6L39.8 34.1C40.3 35.1 39.7 36 38.7 36H31.2L23.5 20.5H16.6L24.2 4.2Z"
          fill="#38BDF8"
        />
      </svg>

      {!compact && (
        <div style={{ minWidth: 0 }}>
          <div
            style={{
              fontFamily: 'var(--font-display)',
              fontSize: size === 'lg' ? '21px' : size === 'sm' ? '13.5px' : '16px',
              fontWeight: 700,
              letterSpacing: size === 'lg' ? '0.16em' : '0.13em',
              lineHeight: 1.15,
              color: '#F0F4F8',
              whiteSpace: 'nowrap',
              display: 'flex',
              alignItems: 'baseline',
              gap: size === 'lg' ? '8px' : '5px',
              textTransform: 'uppercase',
            }}
          >
            <span>ACCESSTWIN</span>
            <span
              style={{
                fontSize: size === 'lg' ? '12px' : '10px',
                fontWeight: 600,
                letterSpacing: '0.06em',
                color: '#AEB8C4',
              }}
            >
              2.0
            </span>
          </div>
          <div
            style={{
              fontSize: size === 'lg' ? '12px' : '10px',
              color: '#AEB8C4',
              letterSpacing: '0.03em',
              marginTop: '2px',
              whiteSpace: 'nowrap',
              overflow: 'hidden',
              textOverflow: 'ellipsis',
            }}
          >
            Identity Security Intelligence
          </div>
        </div>
      )}
    </div>
  );
}
