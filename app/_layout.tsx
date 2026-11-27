import { Stack } from 'expo-router';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { StatusBar } from 'expo-status-bar';
import { useState } from 'react';
import { SafeAreaProvider } from 'react-native-safe-area-context';

export default function RootLayout() {
  const [client] = useState(() => new QueryClient({defaultOptions:{queries:{retry:1,staleTime:15000}}}));
  return <SafeAreaProvider><QueryClientProvider client={client}><StatusBar style="dark"/><Stack screenOptions={{headerShown:false}} /></QueryClientProvider></SafeAreaProvider>;
}
