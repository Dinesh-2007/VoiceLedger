package com.voiceledger.wakeword

import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings
import android.speech.SpeechRecognizer
import androidx.core.content.ContextCompat
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition

class VoiceLedgerWakeWordModule : Module() {
  override fun definition() = ModuleDefinition {
    Name("VoiceLedgerWakeWord")

    AsyncFunction("start") {
      val context = appContext.reactContext ?: return@AsyncFunction false
      val intent = Intent(context, WakeWordService::class.java).apply {
        action = WakeWordService.ACTION_START
      }
      try {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
          ContextCompat.startForegroundService(context, intent)
        } else {
          context.startService(intent)
        }
        true
      } catch (error: Exception) {
        false
      }
    }

    AsyncFunction("pause") {
      val context = appContext.reactContext ?: return@AsyncFunction false
      try {
        context.startService(
          Intent(context, WakeWordService::class.java).apply {
            action = WakeWordService.ACTION_PAUSE
          },
        )
        true
      } catch (error: Exception) {
        false
      }
    }

    AsyncFunction("resume") {
      val context = appContext.reactContext ?: return@AsyncFunction false
      try {
        context.startService(
          Intent(context, WakeWordService::class.java).apply {
            action = WakeWordService.ACTION_RESUME
          },
        )
        true
      } catch (error: Exception) {
        false
      }
    }

    AsyncFunction("stop") {
      val context = appContext.reactContext ?: return@AsyncFunction false
      try {
        context.stopService(Intent(context, WakeWordService::class.java))
        true
      } catch (error: Exception) {
        false
      }
    }

    AsyncFunction("isRunning") {
      WakeWordBus.running
    }

    // Android 10+ blocks an app from opening its own screen from the
    // background. The "Display over other apps" grant is the one exception
    // that also works on a locked phone, so the app checks for it and can
    // send the shopkeeper straight to the right settings page.
    AsyncFunction("canDrawOverlays") {
      val context = appContext.reactContext ?: return@AsyncFunction false
      if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
        Settings.canDrawOverlays(context)
      } else {
        true
      }
    }

    AsyncFunction("openOverlaySettings") {
      val context = appContext.reactContext ?: return@AsyncFunction false
      try {
        val intent = Intent(
          Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
          Uri.parse("package:${context.packageName}"),
        ).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        context.startActivity(intent)
        true
      } catch (error: Exception) {
        false
      }
    }

    AsyncFunction("consumeWakeEvent") {
      WakeWordBus.consume()
    }

    AsyncFunction("isOnDeviceRecognitionAvailable") {
      val context = appContext.reactContext ?: return@AsyncFunction false
      if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
        SpeechRecognizer.isOnDeviceRecognitionAvailable(context)
      } else {
        false
      }
    }
  }
}
