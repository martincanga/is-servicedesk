export type Errors = Record<string, string>;
export function loginErrors(email: string, password: string): Errors {
    return {
        email: !email ? "Enter your email." : "",
        password: !password ? "Enter your password." : "",
    };
}
export function incidentErrors(data: Record<string, string>, editing: boolean): Errors {
    return {
        title: !data.title ? "Enter a title." : "",
        description: !data.description ? "Enter a description." : "",
        priority: !data.priority ? "Choose a priority." : "",
        ...(editing ? { status: !data.status ? "Choose a status." : "" } : {}),
    };
}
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
