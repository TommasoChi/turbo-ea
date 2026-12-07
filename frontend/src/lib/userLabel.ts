/** "Name (email)", or the name alone for a reader who is not shown the e-mail. */
export function userNameWithEmail(name: string, email?: string | null): string {
  return email ? `${name} (${email})` : name;
}
