import { useId } from "react";

/** Tier Zero mark: a speech-bubble "0" (support chat) with a keyhole (only what you may see). */
export default function Logo({ size = 36, title = "Tier Zero" }: { size?: number; title?: string }) {
  const gradient = `tz-${useId().replace(/:/g, "")}`;
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" role="img" aria-label={title}>
      <defs>
        <linearGradient id={gradient} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#4263eb" />
          <stop offset="1" stopColor="#6741d9" />
        </linearGradient>
      </defs>
      <rect width="64" height="64" rx="15" fill={`url(#${gradient})`} />
      <ellipse cx="32" cy="29.5" rx="15.5" ry="18" fill="none" stroke="#fff" strokeWidth="6.5" />
      <path d="M20.5 41 L14 53 L27.5 45.5 Z" fill="#fff" />
      <circle cx="32" cy="26.5" r="4" fill="#fff" />
      <path d="M30 28.5 L28.6 36.5 H35.4 L34 28.5 Z" fill="#fff" />
    </svg>
  );
}
