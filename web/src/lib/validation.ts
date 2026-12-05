export type Errors = Record<string, string>;
export function loginErrors(email: string, password: string): Errors {
  return {
    email: !email ? 'Enter your email.' : '',
    password: !password ? 'Enter your password.' : '',
  };
}
export function showErrors(errors: Errors): boolean {
  for (const [field, message] of Object.entries(errors)) {
    const element = document.getElementById(`${field}-error`)!;
    element.textContent = message;
    element.hidden = !message;
    document.getElementById(field)?.setAttribute('aria-invalid', String(Boolean(message)));
  }
  const first = Object.keys(errors).find(field => errors[field]);
  if (first) document.getElementById(first)?.focus();
  return !first;
}
