import type { Priority, Status } from "./types";

/** Display label and Tailwind badge colours for an enum value. */
interface Label {
    label: string;
    color: string;
}

export const priorities: Record<Priority, Label> = {
    low: { label: "Low", color: "bg-slate-100 text-slate-700 ring-slate-200" },
    medium: { label: "Medium", color: "bg-amber-50 text-amber-800 ring-amber-200" },
    high: { label: "High", color: "bg-red-50 text-red-700 ring-red-200" },
};

export const statuses: Record<Status, Label> = {
    open: { label: "Open", color: "bg-blue-50 text-blue-700 ring-blue-200" },
    in_progress: { label: "In progress", color: "bg-amber-50 text-amber-800 ring-amber-200" },
    closed: { label: "Closed", color: "bg-green-50 text-green-700 ring-green-200" },
};
