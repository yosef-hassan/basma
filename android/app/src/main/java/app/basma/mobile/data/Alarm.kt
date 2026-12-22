package app.basma.mobile.data

import android.app.*
import android.content.*
import android.content.pm.ServiceInfo
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioTrack
import android.os.*
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import app.basma.mobile.MainActivity
import app.basma.mobile.R
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.sin
import kotlin.math.sqrt

/** يأخذ وضعية الجوال مرجعًا، ثم ينبّه إذا ابتعد عنها في عدة قراءات متتالية، فلا تكفي هزة عابرة. */
class MotionDetector(private val limit: Float = 1.6f, private val need: Int = 4, private val warmup: Int = 10) {
    private val base = FloatArray(3)
    private var seen = 0
    private var hits = 0
    fun add(x: Float, y: Float, z: Float): Boolean {
        if (seen < warmup) {
            seen++
            base[0] += (x - base[0]) / seen; base[1] += (y - base[1]) / seen; base[2] += (z - base[2]) / seen
            return false
        }
        val dx = x - base[0]; val dy = y - base[1]; val dz = z - base[2]
        hits = if (sqrt(dx * dx + dy * dy + dz * dz) > limit) hits + 1 else 0
        return hits >= need
    }
}

/** ينبّه فقط بعد أن يكون الجوال قد دخل الجيب فعلًا (قريب ثم بعيد). */
class PocketDetector {
    private var inside = false
    fun add(near: Boolean): Boolean { val out = inside && !near; inside = near; return out }
}

enum class AlarmState { OFF, COUNTDOWN, ARMED, RINGING }

class AlarmService : Service(), SensorEventListener {
    companion object {
        private const val RING_MS = 5 * 60_000L
        private const val CHANNEL = "alarm"
        var state by mutableStateOf(AlarmState.OFF); private set
        var left by mutableStateOf(0); private set
        var reason by mutableStateOf(""); private set

        fun start(c: Context, motion: Boolean, charger: Boolean, pocket: Boolean, delay: Int) = ContextCompat.startForegroundService(
            c, Intent(c, AlarmService::class.java).putExtra("motion", motion).putExtra("charger", charger).putExtra("pocket", pocket).putExtra("delay", delay),
        )
        fun stop(c: Context) { c.stopService(Intent(c, AlarmService::class.java)) }
    }

    private val h = Handler(Looper.getMainLooper())
    private var motion = MotionDetector()
    private val pocket = PocketDetector()
    private var wake: PowerManager.WakeLock? = null
    private var track: AudioTrack? = null
    private var oldVolume = -1
    private var receiver: BroadcastReceiver? = null
    private var opts = Intent()

    override fun onBind(i: Intent?): IBinder? = null

    override fun onStartCommand(i: Intent?, flags: Int, id: Int): Int {
        if (i == null) { stopSelf(); return START_NOT_STICKY }
        if (state != AlarmState.OFF) return START_NOT_STICKY
        opts = i
        getSystemService(NotificationManager::class.java)
            .createNotificationChannel(NotificationChannel(CHANNEL, "إنذار السرقة", NotificationManager.IMPORTANCE_LOW))
        val type = if (Build.VERSION.SDK_INT >= 34) ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE else 0
        ServiceCompat.startForeground(this, 1, note("يبدأ الإنذار بعد لحظات"), type)
        wake = getSystemService(PowerManager::class.java).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "basma:alarm").apply { acquire(24 * 3600_000L) }
        state = AlarmState.COUNTDOWN; left = i.getIntExtra("delay", 10)
        h.postDelayed(::tick, 1000)
        return START_NOT_STICKY
    }

    private fun note(text: String) = NotificationCompat.Builder(this, CHANNEL).setSmallIcon(R.drawable.ic_note)
        .setContentTitle("إنذار السرقة").setContentText(text).setOngoing(true)
        .setContentIntent(PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java).putExtra("page", "ALARM").addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT))
        .build()

    private fun show(text: String) = getSystemService(NotificationManager::class.java).notify(1, note(text))

    private fun tick() {
        left--
        if (left > 0) { h.postDelayed(::tick, 1000); return }
        arm()
    }

    private fun arm() {
        state = AlarmState.ARMED
        show("الإنذار يعمل")
        motion = MotionDetector()
        val sm = getSystemService(SensorManager::class.java)
        if (opts.getBooleanExtra("motion", false)) sm.getDefaultSensor(Sensor.TYPE_ACCELEROMETER)?.let { sm.registerListener(this, it, 100_000) }
        if (opts.getBooleanExtra("pocket", false)) sm.getDefaultSensor(Sensor.TYPE_PROXIMITY)?.let { sm.registerListener(this, it, SensorManager.SENSOR_DELAY_NORMAL) }
        if (opts.getBooleanExtra("charger", false)) {
            receiver = object : BroadcastReceiver() { override fun onReceive(c: Context, i: Intent) = ring("فُصل الشاحن") }
            ContextCompat.registerReceiver(this, receiver, IntentFilter(Intent.ACTION_POWER_DISCONNECTED), ContextCompat.RECEIVER_EXPORTED)
        }
    }

    private fun disarm() {
        getSystemService(SensorManager::class.java).unregisterListener(this)
        receiver?.let { unregisterReceiver(it) }; receiver = null
    }

    override fun onSensorChanged(e: SensorEvent) {
        if (state != AlarmState.ARMED) return
        when (e.sensor.type) {
            Sensor.TYPE_ACCELEROMETER -> if (motion.add(e.values[0], e.values[1], e.values[2])) ring("تحرّك الجوال")
            Sensor.TYPE_PROXIMITY -> if (pocket.add(e.values[0] < e.sensor.maximumRange)) ring("أُخرج الجوال من الجيب")
        }
    }

    override fun onAccuracyChanged(s: Sensor?, a: Int) {}

    private fun ring(why: String) {
        if (state != AlarmState.ARMED) return
        state = AlarmState.RINGING; reason = why
        disarm()
        show("$why. افتح بصمة لإيقاف الإنذار.")
        val am = getSystemService(AudioManager::class.java)
        runCatching {
            oldVolume = am.getStreamVolume(AudioManager.STREAM_ALARM)
            am.setStreamVolume(AudioManager.STREAM_ALARM, am.getStreamMaxVolume(AudioManager.STREAM_ALARM), 0)
        }
        runCatching { track = siren().apply { play() } }
        runCatching { vibrator().vibrate(VibrationEffect.createWaveform(longArrayOf(0, 600, 300), 0)) }
        // بعد خمس دقائق يسكت الصوت ويعود الإنذار إلى المراقبة
        h.postDelayed({ if (state == AlarmState.RINGING) { quiet(); arm() } }, RING_MS)
    }

    private fun vibrator(): Vibrator = if (Build.VERSION.SDK_INT >= 31) getSystemService(VibratorManager::class.java).defaultVibrator
    else @Suppress("DEPRECATION") (getSystemService(VIBRATOR_SERVICE) as Vibrator)

    private fun siren(): AudioTrack {
        val rate = 22_050
        var phase = 0.0
        val pcm = ShortArray(rate) { i ->
            val f = 700 + 900 * (1 - abs(2.0 * i / rate - 1))
            phase += 2 * PI * f / rate
            (sin(phase) * 32_000).toInt().toShort()
        }
        return AudioTrack.Builder()
            .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM).setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build())
            .setAudioFormat(AudioFormat.Builder().setSampleRate(rate).setEncoding(AudioFormat.ENCODING_PCM_16BIT).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
            .setTransferMode(AudioTrack.MODE_STATIC).setBufferSizeInBytes(pcm.size * 2).build()
            .apply { write(pcm, 0, pcm.size); setLoopPoints(0, pcm.size, -1) }
    }

    private fun quiet() {
        track?.run { runCatching { stop() }; release() }; track = null
        runCatching { vibrator().cancel() }
        if (oldVolume >= 0) runCatching { getSystemService(AudioManager::class.java).setStreamVolume(AudioManager.STREAM_ALARM, oldVolume, 0) }
        oldVolume = -1
    }

    override fun onDestroy() {
        h.removeCallbacksAndMessages(null)
        disarm(); quiet()
        wake?.takeIf { it.isHeld }?.release()
        state = AlarmState.OFF; reason = ""
        super.onDestroy()
    }
}
