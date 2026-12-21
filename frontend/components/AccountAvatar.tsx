"use client";

import { useEffect, useState } from "react";

interface AccountAvatarProps {
  src?: string | null;
  name?: string | null;
  email?: string | null;
  size?: "sm" | "lg";
}

export function AccountAvatar({ src, name, email, size = "sm" }: AccountAvatarProps) {
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setFailed(false);
  }, [src]);

  const initials = (name || email || "U").trim().charAt(0).toUpperCase();
  const dims = size === "lg" ? "h-12 w-12 text-lg" : "h-5 w-5 text-[11px]";

  if (src && !failed) {
    return (
      /* eslint-disable-next-line @next/next/no-img-element */
      <img
        src={src}
        alt={name || email || ""}
        referrerPolicy="no-referrer"
        onError={() => setFailed(true)}
        className={`${dims} rounded-full object-cover shrink-0`}
      />
    );
  }

  return (
    <span
      className={`inline-flex ${dims} shrink-0 items-center justify-center rounded-full font-semibold`}
      style={{ backgroundColor: "var(--accent-soft)", color: "var(--accent)" }}
      aria-hidden="true"
    >
      {initials}
    </span>
  );
}
