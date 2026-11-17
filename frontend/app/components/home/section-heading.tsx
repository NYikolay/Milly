import type { ReactNode } from "react";

export function SectionHeading({
  children,
  id,
}: {
  children: ReactNode;
  id?: string;
}) {
  return (
    <h2
      className="px-[15px] text-[16px] font-semibold leading-[19px] text-app-text-secondary"
      id={id}
    >
      {children}
    </h2>
  );
}
