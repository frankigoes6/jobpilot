import * as React from "react";
import { cn } from "../../lib/cn";

type Variante = "default" | "secondary" | "outline" | "destructive";

const variantes: Record<Variante, string> = {
  default: "border-line bg-bleu text-white",
  secondary: "border-line bg-jaune text-encre",
  outline: "border-line bg-card text-card-foreground",
  destructive: "border-line bg-rouge text-white",
};

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  variant?: Variante;
}

export function Badge({ className, variant = "secondary", ...props }: BadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-[3px] border-2 px-1.5 py-0.5 font-mono text-[10.5px] font-bold leading-4",
        variantes[variant],
        className,
      )}
      {...props}
    />
  );
}
