import * as React from "react";
import { cn } from "../../lib/cn";

type Variante = "default" | "secondary" | "ghost" | "outline" | "destructive";
type Taille = "default" | "sm" | "icon" | "icon-sm";

const variantes: Record<Variante, string> = {
  default:
    "border-line bg-bleu text-white shadow-hard-sm hover:bg-bleu/90 disabled:bg-bleu/50",
  secondary:
    "border-line bg-jaune text-encre shadow-hard-sm hover:bg-jaune/90 disabled:bg-jaune/50",
  ghost:
    "border-transparent hover:border-line hover:bg-jaune hover:text-encre",
  outline:
    "border-line bg-card text-card-foreground shadow-hard-sm hover:bg-jaune/40",
  destructive:
    "border-line bg-rouge text-white shadow-hard-sm hover:bg-rouge/90",
};

const tailles: Record<Taille, string> = {
  default: "h-9 px-4 py-2 text-sm",
  sm: "h-8 rounded-[4px] px-3 text-xs",
  icon: "h-9 w-9",
  "icon-sm": "h-8 w-8",
};

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variante;
  size?: Taille;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant = "default", size = "default", type = "button", ...props }, ref) => (
    <button
      ref={ref}
      type={type}
      className={cn(
        "inline-flex shrink-0 items-center justify-center gap-2 whitespace-nowrap rounded-[5px] border-2 font-display font-bold tracking-tight transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background active:translate-x-[1px] active:translate-y-[1px] active:shadow-none disabled:pointer-events-none disabled:opacity-50 disabled:shadow-none",
        variantes[variant],
        tailles[size],
        className,
      )}
      {...props}
    />
  ),
);
Button.displayName = "Button";
