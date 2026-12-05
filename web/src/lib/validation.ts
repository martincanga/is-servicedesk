export type Errors = Record<string, string>;

export const required = (value: string | undefined, message: string): string => (value ? "" : message);

export function loginErrors(email: string, password: string): Errors {
    return {
        email: required(email, "Enter your email."),
        password: required(password, "Enter your password."),
    };
}

export function incidentErrors(data: Record<string, string>, editing: boolean): Errors {
    return {
        title: required(data.title, "Enter a title."),
        description: required(data.description, "Enter a description."),
        priority: required(data.priority, "Choose a priority."),
        ...(editing ? { status: required(data.status, "Choose a status.") } : {}),
    };
}

/** Show each field's message next to it and focus the first invalid field. Returns true when valid. */
export function showErrors(errors: Errors): boolean {
    for (const [field, message] of Object.entries(errors)) {
        const element = document.getElementById(`${field}-error`)!;
        element.textContent = message;
        element.hidden = !message;
        document.getElementById(field)?.setAttribute("aria-invalid", String(Boolean(message)));
    }
    const first = Object.keys(errors).find((field) => errors[field]);
    if (first) document.getElementById(first)?.focus();
    return !first;
}
