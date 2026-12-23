package app.basma.mobile.ui

import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.addPathNodes
import androidx.compose.ui.unit.dp

// أيقونات بصمة نفسها المستعملة في نسخة ويندوز (basma/ui/app.js)
private val PATHS = mapOf(
    "home" to "M3 11l9-7 9 7 M5 10v10h14V10",
    "trash" to "M4 7h16M10 11v6M14 11v6 M5 7l1 12a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2l1-12 M9 7V4h6v3",
    "net" to "M2.5 9a14 14 0 0 1 19 0 M5.5 12.5a9.5 9.5 0 0 1 13 0 M8.5 16a5 5 0 0 1 7 0 M11 19a1 1 0 1 0 2 0a1 1 0 1 0 -2 0z",
    "shield" to "M12 3.5l7 2.5v5.5c0 4.5-3 8-7 9.5-4-1.5-7-5-7-9.5V6z M9 12l2.2 2.2L15.5 10",
    "drive" to "M5 13h14a2 2 0 0 1 2 2v3a2 2 0 0 1 -2 2h-14a2 2 0 0 1 -2 -2v-3a2 2 0 0 1 2 -2z M5 13l2-8h10l2 8 M16.2 16.5a0.8 0.8 0 1 0 1.6 0a0.8 0.8 0 1 0 -1.6 0z",
    "battery" to "M5 7h12a2 2 0 0 1 2 2v6a2 2 0 0 1 -2 2h-12a2 2 0 0 1 -2 -2v-6a2 2 0 0 1 2 -2z M21 10.5v3 M6 10v4M9 10v4",
    "ram" to "M5 7h14a2 2 0 0 1 2 2v6a2 2 0 0 1 -2 2h-14a2 2 0 0 1 -2 -2v-6a2 2 0 0 1 2 -2z M7 11v2M11 11v2M15 11v2M6 17v2M10 17v2M14 17v2M18 17v2",
    "lock" to "M8 10.5h8a3 3 0 0 1 3 3v4a3 3 0 0 1 -3 3h-8a3 3 0 0 1 -3 -3v-4a3 3 0 0 1 3 -3z M8 10.5V8a4 4 0 0 1 8 0v2.5 M10.6 15.5a1.4 1.4 0 1 0 2.8 0a1.4 1.4 0 1 0 -2.8 0z",
    "calendar" to "M7 5h10a3 3 0 0 1 3 3v9a3 3 0 0 1 -3 3h-10a3 3 0 0 1 -3 -3v-9a3 3 0 0 1 3 -3z M8 3.5v3M16 3.5v3M4 10h16 M12 13v2.5l1.8 1",
    "camera" to "M5.5 7h7.5a2.5 2.5 0 0 1 2.5 2.5v5.5a2.5 2.5 0 0 1 -2.5 2.5h-7.5a2.5 2.5 0 0 1 -2.5 -2.5v-5.5a2.5 2.5 0 0 1 2.5 -2.5z M15.5 11.2l5-3v8.1l-5-3z",
    "key" to "M4 15a4 4 0 1 0 8 0a4 4 0 1 0 -8 0z M11 12l8.5-8.5M16 7l2.5 2.5M13.5 9.5L16 12",
    "bell" to "M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9 M10.3 21a1.9 1.9 0 0 0 3.4 0",
    "eye" to "M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7z M9 12a3 3 0 1 0 6 0a3 3 0 1 0 -6 0z",
    "alert" to "M12 4l9 16H3z M12 10v4M12 17v.01",
    "check" to "M5 12l5 5L20 7",
    "arrdn" to "M12 5v14 M6 13l6 6 6-6",
    "arrup" to "M12 19V5 M6 11l6-6 6 6",
    "apps" to "M6 4h2.5a2 2 0 0 1 2 2v2.5a2 2 0 0 1 -2 2h-2.5a2 2 0 0 1 -2 -2v-2.5a2 2 0 0 1 2 -2z M15.5 4h2.5a2 2 0 0 1 2 2v2.5a2 2 0 0 1 -2 2h-2.5a2 2 0 0 1 -2 -2v-2.5a2 2 0 0 1 2 -2z M6 13.5h2.5a2 2 0 0 1 2 2v2.5a2 2 0 0 1 -2 2h-2.5a2 2 0 0 1 -2 -2v-2.5a2 2 0 0 1 2 -2z M16.75 14v5.5M14 16.75h5.5",
    "search" to "M4 11a7 7 0 1 0 14 0a7 7 0 1 0 -14 0z M20 20l-3.5-3.5",
    "finger" to "M12 11c0 3.5-1 6.5-2.5 9 M8.5 7.5A5 5 0 0 1 17 11c0 2-.3 4-.8 5.8 M6 10.5a6.5 6.5 0 0 1 .5-2.5 M6.2 14.5c-.1-.5-.2-1-.2-1.5 M14 11a2 2 0 0 0-4 0c0 2.5-.5 5-1.5 7 M19.5 9.5A8 8 0 0 0 5 6",
    "refresh" to "M4.5 12a7.5 7.5 0 0 1 13-5.1L19.5 9 M19.5 4.5V9H15 M19.5 12a7.5 7.5 0 0 1-13 5.1L4.5 15 M4.5 19.5V15H9",
    "settings" to "M10.3 4.3c.4-1.8 2.9-1.8 3.4 0a1.7 1.7 0 0 0 2.6 1.1c1.5-.9 3.3.8 2.4 2.4a1.7 1.7 0 0 0 1 2.5c1.8.4 1.8 2.9 0 3.4a1.7 1.7 0 0 0-1 2.6c.9 1.5-.8 3.3-2.4 2.4a1.7 1.7 0 0 0-2.6 1c-.4 1.8-2.9 1.8-3.4 0a1.7 1.7 0 0 0-2.6-1c-1.5.9-3.3-.8-2.4-2.4a1.7 1.7 0 0 0-1-2.6c-1.8-.4-1.8-2.9 0-3.4a1.7 1.7 0 0 0 1-2.5c-.9-1.6.8-3.3 2.4-2.4a1.7 1.7 0 0 0 2.6-1.1z M9 12a3 3 0 1 0 6 0a3 3 0 1 0 -6 0z",
    "download" to "M12 4v12M7 11l5 5 5-5 M5 20h14",
    "chev" to "M14.5 7l-5 5 5 5",
    "mic" to "M12 3h0a3 3 0 0 1 3 3v5a3 3 0 0 1 -3 3h-0a3 3 0 0 1 -3 -3v-5a3 3 0 0 1 3 -3z M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3",
    "pin" to "M12 21s-6.5-6-6.5-11a6.5 6.5 0 0 1 13 0c0 5-6.5 11-6.5 11z M9.7 10a2.3 2.3 0 1 0 4.6 0a2.3 2.3 0 1 0 -4.6 0z",
    "user" to "M8 8a4 4 0 1 0 8 0a4 4 0 1 0 -8 0z M4.5 20a7.5 7.5 0 0 1 15 0",
    "msg" to "M5 5h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-8l-4.5 3.5V17H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z M8 11h8",
    "call" to "M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2z",
    "keyboard" to "M5 6h14a2.5 2.5 0 0 1 2.5 2.5v7a2.5 2.5 0 0 1 -2.5 2.5h-14a2.5 2.5 0 0 1 -2.5 -2.5v-7a2.5 2.5 0 0 1 2.5 -2.5z M6.5 10v.01M10 10v.01M14 10v.01M17.5 10v.01M8 14h8",
    "hidden" to "M4 4l16 16M9.5 5.4A10 10 0 0 1 12 5c6.500 0 10 7 10 7a17 17 0 0 1-3 3.700M6 7.200A16.500 16.500 0 0 0 2 12s3.500 7 10 7a10 10 0 0 0 4.500-1.100M10 10a3 3 0 0 0 4 4",
    "desktop" to "M5 4h14a2 2 0 0 1 2 2v8a2 2 0 0 1 -2 2h-14a2 2 0 0 1 -2 -2v-8a2 2 0 0 1 2 -2z M8 20h8M12 16v4",
    "back" to "M9.5 7l5 5-5 5",
    "photo" to "M5 5h14a2 2 0 0 1 2 2v10a2 2 0 0 1 -2 2h-14a2 2 0 0 1 -2 -2v-10a2 2 0 0 1 2 -2z M7 10a2 2 0 1 0 4 0a2 2 0 1 0 -4 0z M21 16l-5-5-8 8",
    "video" to "M5 6h9a2 2 0 0 1 2 2v8a2 2 0 0 1 -2 2h-9a2 2 0 0 1 -2 -2v-8a2 2 0 0 1 2 -2z M16 10l5-3v10l-5-3z",
    "bigfile" to "M14 3.5H7a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-10z M14 3.5v5h5 M12 17.5v-6M9.5 14l2.5-2.5 2.5 2.5",
    "file" to "M14 3v4a1 1 0 0 0 1 1h4 M17 21H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h7l5 5v11a2 2 0 0 1-2 2z",
)

private val cache = HashMap<String, ImageVector>()

fun basmaIcon(name: String): ImageVector = cache.getOrPut(name) {
    ImageVector.Builder(name, 24.dp, 24.dp, 24f, 24f).addPath(
        pathData = addPathNodes(PATHS.getValue(name)),
        stroke = SolidColor(Color.Black),
        strokeLineWidth = 1.8f,
        strokeLineCap = StrokeCap.Round,
        strokeLineJoin = StrokeJoin.Round,
    ).build()
}
