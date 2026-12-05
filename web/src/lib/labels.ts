import type { Priority, Status } from "./types";

/** Display label and Tailwind badge colours (CGA palette) for an enum value. */
interface Label {
    label: string;
    color: string;
}

export const priorities: Record<Priority, Label> = {
    low: { label: "Low", color: "bg-surface text-ink" },
    medium: { label: "Medium", color: "bg-warn text-surface" },
    high: { label: "High", color: "bg-danger text-surface" },
};

export const statuses: Record<Status, Label> = {
    open: { label: "Open", color: "bg-accent text-surface" },
    in_progress: { label: "In progress", color: "bg-warn text-surface" },
    closed: { label: "Closed", color: "bg-done text-surface" },
};
