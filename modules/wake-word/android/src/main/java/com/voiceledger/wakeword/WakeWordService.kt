package com.voiceledger.wakeword

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.util.Log
import java.text.Normalizer
import java.util.Locale

/**
 * Always-on wake-word listener.
 *
 * Android does not let a normal activity keep the microphone open once the
 * screen turns off, so this foreground service owns the microphone instead.
 * It stays alive while the shopkeeper has "Always listen" enabled and can be
 * paused/resumed by the app so the microphone is never opened twice.
 *
 * Detection uses the platform SpeechRecognizer (on-device when available).
 * No audio leaves the device from this service: only the recognised command
 * text is handed to the app through [WakeWordBus].
 */
class WakeWordService : Service(), RecognitionListener {
  companion object {
    private const val TAG = "VoiceLedgerWake"
    const val ACTION_START = "com.voiceledger.wakeword.START"
    const val ACTION_STOP = "com.voiceledger.wakeword.STOP"
    const val ACTION_PAUSE = "com.voiceledger.wakeword.PAUSE"
    const val ACTION_RESUME = "com.voiceledger.wakeword.RESUME"
    private const val CHANNEL_ID = "voiceledger_wake"
    private const val NOTIFICATION_ID = 4211
    private const val WAKE_LOCK_TAG = "VoiceLedger::WakeWord"

    /** Keep these in sync with lib/wakeWord.ts. */
    private val WAKE_WORDS = listOf(
      "hey voiceledger",
      "hey voice ledger",
      "hey voice ledgers",
      "hey voice legend",
      "hey voice logger",
      "hey voiceletter",
      "hey boys ledger",
      "okay voiceledger",
      "okay voice ledger",
      "ok voiceledger",
      "ok voice ledger",
      "ok ledger",
      "okay ledger",
      "a voice ledger",
      "voiceledger",
      "voice ledger",
      "hey ledger",
      "hey voice",
      "namaste dukaan",
      "namaste dukan",
      "namaste shop",
      "hello shop",
      "sun bhai",
      "sunbye",
      "suno bhai",
      // Native-script forms. Android's recogniser returns Tamil/Hindi/Telugu
      // script when the phone language is set to one of them.
      "ஹே வாய்ஸ்லெட்ஜர்",
      "வாய்ஸ்லெட்ஜர்",
      "ஹே லெட்ஜர்",
      "நமஸ்தே துகான்",
      "சொல் பாய்",
      "சொல்லு பாய்",
      "ஹலோ ஷாப்",
      "हे वॉइसलेजर",
      "वॉइसलेजर",
      "हे लेजर",
      "नमस्ते दुकान",
      "सुन भाई",
      "హే వాయిస్లెడ్జర్",
      "వాయిస్లెడ్జర్",
      "నమస్తే దుకాణ్",
    )

    private val CLEAN = Regex("[^\\p{L}\\p{M}\\p{N}\\s]")
    private val SPACES = Regex("\\s+")
    private val TOKEN = Regex("[\\p{L}\\p{M}\\p{N}]+")
    private val WAKE_PREFIX_SEPARATOR = Regex("^(?:[\\s,;:!?।]|\\.(?!\\d))+")

    fun normalize(value: String): String =
      Normalizer.normalize(value, Normalizer.Form.NFC).lowercase(Locale.ROOT)
        .replace(CLEAN, " ")
        .replace(SPACES, " ")
        .trim()

    fun matchWake(text: String): Pair<String, String>? {
      val original = Normalizer.normalize(text, Normalizer.Form.NFC)
      val tokens = TOKEN.findAll(original).toList()
      for (i in tokens.indices) {
        if (tokens[i].range.first > 24) break
        for (word in WAKE_WORDS.sortedByDescending { it.length }) {
          val parts = normalize(word).split(" ")
          if (parts.indices.all { offset ->
              tokens.getOrNull(i + offset)?.value?.lowercase(Locale.ROOT) == parts[offset]
            }) {
            val end = tokens[i + parts.lastIndex].range.last + 1
            return word to original.substring(end).replaceFirst(WAKE_PREFIX_SEPARATOR, "").trim()
          }
        }
      }
      return null
    }
  }

  private val handler = Handler(Looper.getMainLooper())
  private var recognizer: SpeechRecognizer? = null
  private var shouldRun = false
  private var listening = false
  private var awaitingCommand = false
  private var restartRunnable: Runnable? = null
  private var wakeLock: PowerManager.WakeLock? = null
  private var consecutiveErrors = 0

  override fun onBind(intent: Intent?): IBinder? = null

  override fun onCreate() {
    super.onCreate()
    WakeWordBus.running = true
  }

  override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
    if (intent == null) {
      // The system restarted the service after killing the process. Resume
      // listening because the shopkeeper already opted in.
      startInForeground()
      resumeListening()
      return START_STICKY
    }
    when (intent.action) {
      ACTION_STOP -> {
        stopSelf()
        return START_NOT_STICKY
      }
      ACTION_PAUSE -> {
        pauseListening()
        return START_STICKY
      }
      ACTION_RESUME -> {
        resumeListening()
        return START_STICKY
      }
      else -> {
        startInForeground()
        // Starting the service does not take the microphone. The app keeps its
        // own foreground listener until it actually goes to the background.
        pauseListening()
        return START_STICKY
      }
    }
  }

  override fun onTaskRemoved(rootIntent: Intent?) {
    // Keep listening even if the user swipes the app away.
    super.onTaskRemoved(rootIntent)
  }

  private fun resumeListening() {
    if (shouldRun) return
    startInForeground()
    shouldRun = true
    awaitingCommand = false
    consecutiveErrors = 0
    acquireWakeLock()
    updateNotification()
    startListening()
  }

  private fun pauseListening() {
    shouldRun = false
    awaitingCommand = false
    listening = false
    restartRunnable?.let { handler.removeCallbacks(it) }
    restartRunnable = null
    try {
      recognizer?.cancel()
    } catch (_: Exception) {
      // The recognizer may already be idle.
    }
    releaseWakeLock()
    updateNotification()
  }

  private fun startInForeground() {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
      val manager = getSystemService(NotificationManager::class.java)
      if (manager.getNotificationChannel(CHANNEL_ID) == null) {
        val channel = NotificationChannel(
          CHANNEL_ID,
          "Voice wake word",
          NotificationManager.IMPORTANCE_LOW,
        )
        channel.description = "Keeps VoiceLedger ready for \"Hey VoiceLedger\""
        channel.setShowBadge(false)
        manager.createNotificationChannel(channel)
      }
    }
    val notification = buildNotification()
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
      startForeground(
        NOTIFICATION_ID,
        notification,
        ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE,
      )
    } else {
      startForeground(NOTIFICATION_ID, notification)
    }
  }

  private fun updateNotification() {
    if (!WakeWordBus.running) return
    try {
      val manager = getSystemService(NotificationManager::class.java)
      manager.notify(NOTIFICATION_ID, buildNotification())
    } catch (error: Exception) {
      Log.w(TAG, "Could not update notification", error)
    }
  }

  private fun buildNotification(): Notification {
    val launch = packageManager.getLaunchIntentForPackage(packageName)
    val contentIntent = if (launch != null) {
      PendingIntent.getActivity(
        this,
        0,
        launch,
        PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
      )
    } else null
    val stopIntent = Intent(this, WakeWordService::class.java).setAction(ACTION_STOP)
    val stopPending = PendingIntent.getService(
      this,
      1,
      stopIntent,
      PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
    )
    val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
      Notification.Builder(this, CHANNEL_ID)
    } else {
      Notification.Builder(this)
    }
    builder
      .setContentTitle(
        if (shouldRun) "VoiceLedger is listening" else "VoiceLedger is ready",
      )
      .setContentText(
        if (shouldRun) {
          "Say \"Hey VoiceLedger\" to give a shop command"
        } else {
          "Screen-off wake word is on. Lock the phone and say \"Hey VoiceLedger\"."
        },
      )
      .setSmallIcon(android.R.drawable.ic_btn_speak_now)
      .setOngoing(true)
      .setCategory(Notification.CATEGORY_SERVICE)
      .addAction(
        Notification.Action.Builder(
          android.R.drawable.ic_menu_close_clear_cancel,
          "Stop listening",
          stopPending,
        ).build(),
      )
    if (contentIntent != null) builder.setContentIntent(contentIntent)
    return builder.build()
  }

  private fun acquireWakeLock() {
    try {
      if (wakeLock == null) {
        val power = getSystemService(Context.POWER_SERVICE) as PowerManager
        wakeLock = power.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, WAKE_LOCK_TAG)
        wakeLock?.setReferenceCounted(false)
      }
      wakeLock?.acquire()
    } catch (error: Exception) {
      Log.w(TAG, "Wake lock unavailable", error)
    }
  }

  private fun releaseWakeLock() {
    try {
      wakeLock?.release()
    } catch (_: Exception) {
      // Already released.
    }
  }

  private fun startListening() {
    if (!shouldRun) return
    handler.post {
      if (!shouldRun) return@post
      try {
        if (recognizer == null) {
          recognizer = if (
            Build.VERSION.SDK_INT >= Build.VERSION_CODES.S &&
            SpeechRecognizer.isOnDeviceRecognitionAvailable(this)
          ) {
            SpeechRecognizer.createOnDeviceSpeechRecognizer(this)
          } else {
            SpeechRecognizer.createSpeechRecognizer(this)
          }
          recognizer?.setRecognitionListener(this)
        }
        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
          putExtra(
            RecognizerIntent.EXTRA_LANGUAGE_MODEL,
            RecognizerIntent.LANGUAGE_MODEL_FREE_FORM,
          )
          putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, false)
          putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
          putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, packageName)
          if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            // The Android recognizer may ignore this if its language models are unavailable.
            putExtra(RecognizerIntent.EXTRA_ENABLE_LANGUAGE_DETECTION, true)
            putExtra(RecognizerIntent.EXTRA_ENABLE_LANGUAGE_SWITCH, RecognizerIntent.LANGUAGE_SWITCH_BALANCED)
            putStringArrayListExtra(
              RecognizerIntent.EXTRA_LANGUAGE_SWITCH_ALLOWED_LANGUAGES,
              arrayListOf("en-IN", "en-US", "ta-IN", "hi-IN", "te-IN"),
            )
          }
          putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, 1200L)
          putExtra(
            RecognizerIntent.EXTRA_SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS,
            1200L,
          )
          putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_MINIMUM_LENGTH_MILLIS, 700L)
        }
        listening = true
        recognizer?.startListening(intent)
      } catch (error: Exception) {
        listening = false
        Log.w(TAG, "Could not start listening", error)
        scheduleRestart(1500)
      }
    }
  }

  private fun scheduleRestart(delayMillis: Long) {
    if (!shouldRun) return
    restartRunnable?.let { handler.removeCallbacks(it) }
    val runnable = Runnable {
      restartRunnable = null
      startListening()
    }
    restartRunnable = runnable
    handler.postDelayed(runnable, delayMillis)
  }

  private fun triggerWake(transcript: String) {
    pauseListening()
    WakeWordBus.emit(transcript.ifBlank { null })
    try {
      val launch = packageManager.getLaunchIntentForPackage(packageName)
      if (launch != null) {
        launch.addFlags(
          Intent.FLAG_ACTIVITY_NEW_TASK or
            Intent.FLAG_ACTIVITY_SINGLE_TOP or
            Intent.FLAG_ACTIVITY_REORDER_TO_FRONT,
        )
        launch.putExtra("voiceledger_wake", true)
        launch.putExtra("voiceledger_transcript", transcript)
        startActivity(launch)
      }
    } catch (error: Exception) {
      Log.w(TAG, "Could not open VoiceLedger", error)
    }
  }

  override fun onReadyForSpeech(params: Bundle?) {
    consecutiveErrors = 0
  }

  override fun onBeginningOfSpeech() {}
  override fun onRmsChanged(rmsdB: Float) {}
  override fun onBufferReceived(buffer: ByteArray?) {}
  override fun onEndOfSpeech() {}

  override fun onPartialResults(partialResults: Bundle?) {
    // Final results are used so the whole command arrives at once.
  }

  override fun onResults(results: Bundle?) {
    listening = false
    if (!shouldRun) return
    val text = results
      ?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
      ?.firstOrNull()
      ?.trim()
      .orEmpty()

    if (text.isEmpty()) {
      scheduleRestart(350)
      return
    }

    if (awaitingCommand) {
      awaitingCommand = false
      triggerWake(text)
      return
    }

    val match = matchWake(text)
    if (match == null) {
      scheduleRestart(250)
      return
    }

    val remainder = match.second
    if (remainder.length >= 2) {
      triggerWake(remainder)
    } else {
      // The wake word came alone: keep listening for the command that follows.
      awaitingCommand = true
      scheduleRestart(120)
    }
  }

  override fun onError(error: Int) {
    listening = false
    if (!shouldRun) return
    when (error) {
      SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> {
        Log.w(TAG, "Microphone permission missing; pausing wake service")
        pauseListening()
      }
      SpeechRecognizer.ERROR_CLIENT -> scheduleRestart(700)
      SpeechRecognizer.ERROR_RECOGNIZER_BUSY -> scheduleRestart(1200)
      SpeechRecognizer.ERROR_NO_MATCH -> scheduleRestart(250)
      SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> scheduleRestart(250)
      else -> {
        consecutiveErrors += 1
        scheduleRestart(if (consecutiveErrors > 3) 2500 else 900)
      }
    }
  }

  override fun onEvent(eventType: Int, params: Bundle?) {}

  override fun onDestroy() {
    shouldRun = false
    handler.removeCallbacksAndMessages(null)
    try {
      recognizer?.destroy()
    } catch (_: Exception) {
      // Nothing to clean up.
    }
    recognizer = null
    releaseWakeLock()
    wakeLock = null
    WakeWordBus.running = false
    super.onDestroy()
  }
}
