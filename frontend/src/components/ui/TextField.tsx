import { useId, type InputHTMLAttributes } from "react";

type TextFieldProps = InputHTMLAttributes<HTMLInputElement> & {
  label: string;
  optional?: boolean;
};

export function TextField({ id, label, optional = false, className = "", ...props }: TextFieldProps) {
  const generatedId = useId();
  const inputId = id ?? generatedId;
  return (
    <label className="field-label" htmlFor={inputId}>
      <span>{label}{optional && <span className="field-label__optional">Optional</span>}</span>
      <input id={inputId} className={`field-control ${className}`.trim()} {...props} />
    </label>
  );
}
