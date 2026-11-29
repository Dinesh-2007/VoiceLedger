import { PermissionsAndroid, Platform } from "react-native";
import { requireOptionalNativeModule } from "expo-modules-core";

export type WakeEvent = { transcript?: string | null };

type NativeWakeModule = {
  start(): Promise<boolean>;
  pause(): Promise<boolean>;
  resume(): Promise<boolean>;
  stop(): Promise<boolean>;
  isRunning(): Promise<boolean>;
  consumeWakeEvent(): Promise<WakeEvent | null>;
  isOnDeviceRecognitionAvailable(): Promise<boolean>;
  canDrawOverlays(): Promise<boolean>;
  openOverlaySettings(): Promise<boolean>;
};

let native: NativeWakeModule | null = null;
try {
  native = requireOptionalNativeModule<NativeWakeModule>("VoiceLedgerWakeWord");
} catch {
  native = null;
}

/** True only in a custom Android build, never in Expo Go or on the web. */
export const nativeWakeSupported = !!native;

export async function startNativeWake(): Promise<boolean> {
  if (!native) return false;
  try {
    return await native.start();
  } catch {
    return false;
  }
}

export async function stopNativeWake(): Promise<boolean> {
  if (!native) return false;
  try {
    return await native.stop();
  } catch {
    return false;
  }
}

export async function pauseNativeWake(): Promise<boolean> {
  if (!native) return false;
  try {
    return await native.pause();
  } catch {
    return false;
  }
}

export async function resumeNativeWake(): Promise<boolean> {
  if (!native) return false;
  try {
    return await native.resume();
  } catch {
    return false;
  }
}

export async function isNativeWakeRunning(): Promise<boolean> {
  if (!native) return false;
  try {
    return await native.isRunning();
  } catch {
    return false;
  }
}

export async function consumeNativeWakeEvent(): Promise<WakeEvent | null> {
  if (!native) return null;
  try {
    return await native.consumeWakeEvent();
  } catch {
    return null;
  }
}

export async function isOnDeviceRecognitionAvailable(): Promise<boolean> {
  if (!native) return false;
  try {
    return await native.isOnDeviceRecognitionAvailable();
  } catch {
    return false;
  }
}

export async function canDrawOverlays(): Promise<boolean> {
  if (!native) return false;
  try {
    return await native.canDrawOverlays();
  } catch {
    return false;
  }
}

export async function openOverlaySettings(): Promise<boolean> {
  if (!native) return false;
  try {
    return await native.openOverlaySettings();
  } catch {
    return false;
  }
}

export async function ensureNotificationPermission(): Promise<boolean> {
  if (Platform.OS !== "android") return true;
  if (typeof Platform.Version === "number" && Platform.Version < 33) return true;
  try {
    const permission = (PermissionsAndroid.PERMISSIONS as any).POST_NOTIFICATIONS;
    if (!permission) return true;
    const result = await PermissionsAndroid.request(permission);
    return result === PermissionsAndroid.RESULTS.GRANTED;
  } catch {
    return false;
  }
}
