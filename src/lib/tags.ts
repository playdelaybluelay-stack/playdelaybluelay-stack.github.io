export const tagSlug = (tag: string): string => tag.trim().normalize("NFC").toLowerCase().replace(/[\s/]+/g, "-");

export const tagUrl = (tag: string): string => `/tags/${tagSlug(tag)}/`;
