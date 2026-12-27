const dateTime = new Intl.DateTimeFormat(undefined, {
  weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit",
});

export const formatDateTime = (value) => dateTime.format(new Date(value));
export const formatRuntime = (minutes) => `${Math.floor(minutes / 60)}h ${minutes % 60}m`;
export const coins = (amount) => `${amount.toLocaleString()} coins`;
