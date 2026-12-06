const timestampHasTimezone = /(?:z|[+-]\d{2}:?\d{2})$/i;

export function parseUtcTimestamp(timestamp: string): Date {
  const value = timestamp.trim();
  return new Date(timestampHasTimezone.test(value) ? value : `${value}Z`);
}

export function relativeTime(timestamp?: string | null): string {
  if (!timestamp) return "Recently added";
  const date = parseUtcTimestamp(timestamp);
  if (Number.isNaN(date.getTime())) return "Recently added";
  const hours = Math.max(0, Math.floor((Date.now() - date.getTime()) / 3_600_000));
  if (hours < 1) return "Just now";
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  return `${days}d ago`;
}
