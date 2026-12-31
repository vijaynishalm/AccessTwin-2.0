import { useId } from 'react';

interface InfoTooltipProps {
  text: string;
  label?: string;
}

export function InfoTooltip({ text, label = 'More information' }: InfoTooltipProps) {
  const tooltipId = useId();

  return (
    <span className="tooltip-wrap">
      <button
        type="button"
        className="tooltip-btn"
        aria-label={label}
        aria-describedby={tooltipId}
      >
        ?
      </button>
      <span id={tooltipId} role="tooltip" className="tooltip-bubble">
        {text}
      </span>
    </span>
  );
}
