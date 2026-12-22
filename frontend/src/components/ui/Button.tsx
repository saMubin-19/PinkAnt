import type { ButtonHTMLAttributes } from "react";

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary";
};

export function Button({ variant = "primary", className = "", ...props }: ButtonProps) {
  const classes = [`button-${variant}`, className].filter(Boolean).join(" ");
  return <button className={classes} {...props} />;
}
