const format = (options) => {
  const formatter = new Intl.DateTimeFormat(undefined, options);
  return (value) => formatter.format(new Date(value));
};

export const formatDateTime = format({ weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
export const formatTime = format({ hour: "numeric", minute: "2-digit" });
export const formatWeekday = format({ weekday: "short" });
const formatDate = format({ weekday: "short", day: "numeric", month: "short" });

export const dayKey = (value) => new Date(value).toDateString();

/** "Today", "Tomorrow" or "Wed 30 Dec". */
export function formatDay(value) {
  const tomorrow = new Date();
  tomorrow.setDate(tomorrow.getDate() + 1);
  if (dayKey(value) === dayKey(new Date())) return "Today";
  if (dayKey(value) === dayKey(tomorrow)) return "Tomorrow";
  return formatDate(value);
}

/** [["Today", [show, ...]], ...] in the order given. */
export const byDay = (shows) => Object.entries(Object.groupBy(shows, (show) => formatDay(show.starts_at)));

export const formatRuntime = (minutes) => `${Math.floor(minutes / 60)}h ${minutes % 60}m`;
export const coins = (amount) => `${amount.toLocaleString()} coins`;
