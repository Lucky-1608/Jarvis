import type { CapacitorConfig } from '@capacitor/cli';

const config: CapacitorConfig = {
  appId: 'com.jarvis.app',
  appName: 'Jarvis',
  webDir: 'dist',
  // Native bridge permissions belong to the bundled client only.
  server: {
    androidScheme: 'https',
    cleartext: false,
  },
};

export default config;
