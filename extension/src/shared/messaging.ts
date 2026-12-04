import type {
  ContentMessage,
  ExtensionMessage,
  RequestedTab,
} from "./protocol";

const REQUESTED_TAB_KEY = "researchbridge.requestedTab";

export async function sendRuntimeMessage<T>(message: ExtensionMessage): Promise<T> {
  const response = await chrome.runtime.sendMessage(message);
  if (response === undefined) {
    throw new Error("The ResearchBridge service worker did not respond.");
  }
  return response as T;
}

export async function sendContentMessage<T>(
  tabId: number,
  message: ContentMessage,
): Promise<T> {
  return (await chrome.tabs.sendMessage(tabId, message)) as T;
}

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "An unexpected extension error occurred.";
}

export async function setRequestedTab(tab: RequestedTab): Promise<void> {
  await chrome.storage.session.set({ [REQUESTED_TAB_KEY]: tab });
}

export async function getRequestedTab(): Promise<RequestedTab | null> {
  const stored = await chrome.storage.session.get(REQUESTED_TAB_KEY);
  const value = stored[REQUESTED_TAB_KEY];
  if (
    value === "summary" ||
    value === "ask" ||
    value === "future" ||
    value === "code" ||
    value === "compare" ||
    value === "settings"
  ) {
    return value;
  }
  return null;
}

export async function openSidePanel(
  tab: chrome.tabs.Tab,
  requestedTab: RequestedTab,
): Promise<void> {
  if (tab.windowId === undefined) {
    throw new Error("The active window is unavailable.");
  }
  await chrome.sidePanel.open({ windowId: tab.windowId });
  await setRequestedTab(requestedTab);
}
