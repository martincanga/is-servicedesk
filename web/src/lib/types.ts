// Response shapes from docs/openapi.yaml.

export type Priority = "low" | "medium" | "high";
export type Status = "open" | "in_progress" | "closed";

export interface Incident {
    id: number;
    title: string;
    description: string;
    priority: Priority;
    status: Status;
    created_at: string;
    updated_at: string;
}

export interface IncidentPage {
    items: Incident[];
    page: number;
    per_page: number;
    total: number;
    pages: number;
}

export interface Comment {
    id: number;
    incident_id: number;
    user_id: number | null;
    user_name: string | null;
    comment: string;
    created_at: string;
}

export interface ApiError {
    error: "bad_request" | "unauthorized" | "not_found" | "internal_error";
    message: string;
}

export interface Tokens {
    access_token: string;
    refresh_token: string;
}
