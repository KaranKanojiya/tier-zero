import { useId } from "react";

/** Tier Zero mark: a "0" (tier zero, the first line of support) with an AI spark inside. */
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
      <circle cx="32" cy="32" r="17" fill="none" stroke="#fff" strokeWidth="6" />
      <path d="M32 22 C33 29 35 31 42 32 C35 33 33 35 32 42 C31 35 29 33 22 32 C29 31 31 29 32 22 Z" fill="#fff" />
    </svg>
  );
}
