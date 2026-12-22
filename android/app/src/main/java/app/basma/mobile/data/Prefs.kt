package app.basma.mobile.data

import android.content.Context
import android.content.SharedPreferences
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue

enum class Look(val label: String) { SYSTEM("حسب الجوال"), LIGHT("فاتح"), DARK("غامق") }

/** إعدادات التطبيق، وتُطبّق فور تغييرها. */
object Prefs {
    private lateinit var p: SharedPreferences
    var look by mutableStateOf(Look.SYSTEM); private set
    var motion by mutableStateOf(true); private set
    var charger by mutableStateOf(true); private set
    var pocket by mutableStateOf(false); private set
    var delay by mutableStateOf(10); private set

    fun init(c: Context) {
        p = c.getSharedPreferences("settings", Context.MODE_PRIVATE)
        look = runCatching { Look.valueOf(p.getString("look", null)!!) }.getOrDefault(Look.SYSTEM)
        motion = p.getBoolean("motion", true); charger = p.getBoolean("charger", true)
        pocket = p.getBoolean("pocket", false); delay = p.getInt("delay", 10)
    }
    fun chooseLook(v: Look) { look = v; p.edit().putString("look", v.name).apply() }
    fun chooseMotion(v: Boolean) { motion = v; p.edit().putBoolean("motion", v).apply() }
    fun chooseCharger(v: Boolean) { charger = v; p.edit().putBoolean("charger", v).apply() }
    fun choosePocket(v: Boolean) { pocket = v; p.edit().putBoolean("pocket", v).apply() }
    fun chooseDelay(v: Int) { delay = v; p.edit().putInt("delay", v).apply() }
}
