import { request } from "@/lib/api";

export type Notice = { id: number; kind: string; title: string; text: string; link: string; created_at: string; read: boolean };
export type NoticeList = { items: Notice[]; unread: number };
export type NoticeKinds = { kinds: { key: string; label: string; on: boolean }[] };

export const SUMMARY_KEY = ["notifications", "summary"] as const;
export const LIST_KEY = ["notifications", "list"] as const;
export const SETTINGS_KEY = ["notifications", "settings"] as const;

export type ChatStatus = { discord: boolean; telegram: boolean; telegram_available: boolean };
export const CHAT_KEY = ["notifications", "chat"] as const;

export const chatApi = {
  status: () => request<ChatStatus>("GET", "/chat-alerts"),
  discord: (webhook: string) => request<ChatStatus>("PUT", "/chat-alerts/discord", { webhook }),
  telegramStart: () => request<{ link: string }>("POST", "/chat-alerts/telegram/start"),
  telegramConfirm: () => request<ChatStatus>("POST", "/chat-alerts/telegram/confirm"),
  telegramRemove: () => request<ChatStatus>("DELETE", "/chat-alerts/telegram"),
  test: () => request<{ ok: boolean }>("POST", "/chat-alerts/test"),
};

export const noticeApi = {
  summary: () => request<{ unread: number }>("GET", "/notifications/summary"),
  list: (limit = 100) => request<NoticeList>("GET", `/notifications?limit=${limit}`),
  read: (id: number) => request<{ unread: number }>("POST", `/notifications/${id}/read`),
  readAll: () => request<{ unread: number }>("POST", "/notifications/read-all"),
  clearAll: () => request<{ unread: number }>("POST", "/notifications/clear"),
  clearOne: (id: number) => request<{ unread: number }>("DELETE", `/notifications/${id}`),
  settings: () => request<NoticeKinds>("GET", "/notifications/settings"),
  saveSettings: (muted: string[]) => request<NoticeKinds>("PUT", "/notifications/settings", { muted }),
};
