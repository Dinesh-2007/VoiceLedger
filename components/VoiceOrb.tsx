import React, { useEffect, useMemo, useRef } from "react";
import {
  Animated,
  Easing,
  Pressable,
  StyleSheet,
  View,
  type StyleProp,
  type ViewStyle,
} from "react-native";
import { Mic, Sparkles } from "lucide-react-native";

export type OrbState =
  | "idle"
  | "listening"
  | "thinking"
  | "speaking"
  | "success"
  | "error";

const PALETTES: Record<OrbState, { core: string; glow: string; ring: string }> = {
  idle: { core: "#6D28D9", glow: "#A78BFA", ring: "#C4B5FD" },
  listening: { core: "#7C3AED", glow: "#22D3EE", ring: "#818CF8" },
  thinking: { core: "#4F46E5", glow: "#F59E0B", ring: "#A5B4FC" },
  speaking: { core: "#0F766E", glow: "#34D399", ring: "#5EEAD4" },
  success: { core: "#15803D", glow: "#4ADE80", ring: "#86EFAC" },
  error: { core: "#B91C1C", glow: "#F87171", ring: "#FCA5A5" },
};

export function VoiceOrb({
  state,
  level = 0,
  size = 148,
  onPress,
  disabled = false,
  style,
}: {
  state: OrbState;
  /** Microphone metering in dB, typically -60..0. */
  level?: number;
  size?: number;
  onPress?: () => void;
  disabled?: boolean;
  style?: StyleProp<ViewStyle>;
}) {
  const pulse = useRef(new Animated.Value(0)).current;
  const spin = useRef(new Animated.Value(0)).current;
  const breathe = useRef(new Animated.Value(0)).current;
  const palette = PALETTES[state] ?? PALETTES.idle;

  // Normalise the hardware meter into a 0..1 loudness value. Devices that do
  // not report metering send -160, which collapses to zero.
  const loudness = useMemo(() => {
    if (typeof level !== "number" || !Number.isFinite(level) || level <= -100) {
      return 0;
    }
    return Math.max(0, Math.min(1, (level + 58) / 48));
  }, [level]);

  useEffect(() => {
    pulse.setValue(0);
    const active =
      state === "listening" ||
      state === "thinking" ||
      state === "speaking" ||
      state === "success";
    if (!active) return;
    const duration =
      state === "thinking" ? 1300 : state === "speaking" ? 900 : 1700;
    const loop = Animated.loop(
      Animated.timing(pulse, {
        toValue: 1,
        duration,
        easing: Easing.out(Easing.ease),
        useNativeDriver: true,
      }),
    );
    loop.start();
    return () => {
      loop.stop();
      pulse.setValue(0);
    };
  }, [pulse, state]);

  useEffect(() => {
    if (state !== "thinking") {
      spin.setValue(0);
      return;
    }
    const loop = Animated.loop(
      Animated.timing(spin, {
        toValue: 1,
        duration: 2200,
        easing: Easing.linear,
        useNativeDriver: true,
      }),
    );
    loop.start();
    return () => {
      loop.stop();
      spin.setValue(0);
    };
  }, [spin, state]);

  useEffect(() => {
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(breathe, {
          toValue: 1,
          duration: 1800,
          easing: Easing.inOut(Easing.ease),
          useNativeDriver: true,
        }),
        Animated.timing(breathe, {
          toValue: 0,
          duration: 1800,
          easing: Easing.inOut(Easing.ease),
          useNativeDriver: true,
        }),
      ]),
    );
    loop.start();
    return () => loop.stop();
  }, [breathe]);

  const ringOne = pulse.interpolate({
    inputRange: [0, 1],
    outputRange: [1, 1.55],
  });
  const ringTwo = pulse.interpolate({
    inputRange: [0, 1],
    outputRange: [1, 1.28],
  });
  const ringOpacity = pulse.interpolate({
    inputRange: [0, 0.15, 1],
    outputRange: [0.55, 0.4, 0],
  });
  const spinDeg = spin.interpolate({
    inputRange: [0, 1],
    outputRange: ["0deg", "360deg"],
  });
  const breatheScale = breathe.interpolate({
    inputRange: [0, 1],
    outputRange: [1, 1.035],
  });
  const loudnessScale = 1 + loudness * 0.12;
  const coreScale = Animated.multiply(
    breatheScale,
    state === "listening" ? loudnessScale : 1,
  );
  const coreSize = size * 0.64;

  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={
        state === "listening"
          ? "Listening. Tap to stop."
          : state === "thinking"
            ? "Thinking"
            : state === "speaking"
              ? "Speaking"
              : "Tap to speak"
      }
      disabled={disabled}
      onPress={onPress}
      style={[{ width: size, height: size }, styles.wrap, style]}
    >
      <Animated.View
        pointerEvents="none"
        style={[
          styles.ring,
          {
            width: size,
            height: size,
            borderRadius: size / 2,
            borderColor: palette.ring,
            opacity: ringOpacity,
            transform: [{ scale: ringOne }],
          },
        ]}
      />
      <Animated.View
        pointerEvents="none"
        style={[
          styles.ring,
          {
            width: size,
            height: size,
            borderRadius: size / 2,
            borderColor: palette.glow,
            opacity: ringOpacity,
            transform: [{ scale: ringTwo }],
          },
        ]}
      />
      {state === "thinking" ? (
        <Animated.View
          pointerEvents="none"
          style={[
            styles.spinner,
            {
              width: size * 0.9,
              height: size * 0.9,
              borderRadius: (size * 0.9) / 2,
              borderTopColor: palette.glow,
              borderRightColor: palette.ring,
              transform: [{ rotate: spinDeg }],
            },
          ]}
        />
      ) : null}
      <Animated.View
        style={[
          styles.halo,
          {
            width: size * 0.82,
            height: size * 0.82,
            borderRadius: (size * 0.82) / 2,
            backgroundColor: palette.glow,
            opacity: state === "idle" ? 0.16 : 0.24,
            transform: [{ scale: coreScale }],
          },
        ]}
      />
      <Animated.View
        style={[
          styles.core,
          {
            width: coreSize,
            height: coreSize,
            borderRadius: coreSize / 2,
            backgroundColor: palette.core,
            borderColor: palette.glow,
            transform: [{ scale: coreScale }],
            opacity: disabled ? 0.6 : 1,
          },
        ]}
      >
        <View
          style={[
            styles.sheen,
            {
              width: coreSize * 0.72,
              height: coreSize * 0.72,
              borderRadius: (coreSize * 0.72) / 2,
            },
          ]}
        />
        {state === "success" ? (
          <Sparkles color="#FFFFFF" size={coreSize * 0.34} />
        ) : (
          <Mic color="#FFFFFF" size={coreSize * 0.36} />
        )}
      </Animated.View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  wrap: { alignItems: "center", justifyContent: "center" },
  ring: { position: "absolute", borderWidth: 2 },
  spinner: {
    position: "absolute",
    borderWidth: 3,
    borderColor: "transparent",
  },
  halo: { position: "absolute" },
  core: {
    alignItems: "center",
    justifyContent: "center",
    borderWidth: 2,
    shadowColor: "#4C1D95",
    shadowOpacity: 0.35,
    shadowRadius: 18,
    shadowOffset: { width: 0, height: 8 },
    elevation: 10,
  },
  sheen: {
    position: "absolute",
    top: "8%",
    left: "12%",
    backgroundColor: "rgba(255,255,255,0.16)",
  },
});
