import { AlertTriangle, Check, RotateCcw, ShieldAlert, X } from "lucide-react";

interface StatusBadgeProps {
  variant: "pass" | "fail" | "regression" | "injected" | "replayed";
  label?: string;
}

export function StatusBadge({ variant, label }: StatusBadgeProps) {
  if (variant === "pass") {
    return (
      <span className="badge badge-pass">
        <Check size={12} aria-hidden="true" />
        <span>{label ?? "PASS"}</span>
      </span>
    );
  }
  if (variant === "regression") {
    return (
      <span className="badge badge-fail">
        <AlertTriangle size={12} aria-hidden="true" />
        <span>{label ?? "REGRESSION"}</span>
      </span>
    );
  }
  if (variant === "injected") {
    return (
      <span className="badge badge-injected">
        <ShieldAlert size={12} aria-hidden="true" />
        <span>{label ?? "INJECTED"}</span>
      </span>
    );
  }
  if (variant === "replayed") {
    return (
      <span className="badge badge-replayed">
        <RotateCcw size={12} aria-hidden="true" />
        <span>{label ?? "REPLAYED"}</span>
      </span>
    );
  }
  return (
    <span className="badge badge-fail">
      <X size={12} aria-hidden="true" />
      <span>{label ?? "FAIL"}</span>
    </span>
  );
}
