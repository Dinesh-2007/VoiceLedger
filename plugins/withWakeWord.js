// Adds the always-on wake-word service requirements to the generated Android
// project. The service itself lives in modules/wake-word.
const { withAndroidManifest } = require("expo/config-plugins");

module.exports = function withWakeWord(config) {
  return withAndroidManifest(config, (config) => {
    const application = config.modResults.manifest.application?.[0];
    if (application) {
      const activities = application.activity || [];
      for (const activity of activities) {
        if (activity.$?.["android:name"] === ".MainActivity") {
          activity.$["android:showWhenLocked"] = "true";
          activity.$["android:turnScreenOn"] = "true";
        }
      }
    }
    return config;
  });
};
