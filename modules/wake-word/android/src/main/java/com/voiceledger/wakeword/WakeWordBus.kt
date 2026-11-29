package com.voiceledger.wakeword

/**
 * Process-wide hand-off between the background wake-word service and the
 * React Native app. The service drops a pending wake event before launching
 * MainActivity; the app polls [consume] and starts recording the command.
 */
object WakeWordBus {
  @Volatile
  var running: Boolean = false

  @Volatile
  private var pending: String? = null

  @Volatile
  private var hasPending: Boolean = false

  @Synchronized
  fun emit(transcript: String?) {
    pending = transcript
    hasPending = true
  }

  @Synchronized
  fun consume(): Map<String, Any?>? {
    if (!hasPending) return null
    val transcript = pending
    pending = null
    hasPending = false
    return mapOf("transcript" to transcript)
  }
}
