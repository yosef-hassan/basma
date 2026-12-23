package app.basma.mobile.data

import android.Manifest.permission as P
import android.content.ContentResolver
import android.content.ContentUris
import android.content.ContentValues
import android.content.Context
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.provider.MediaStore
import java.io.InputStream
import java.security.MessageDigest

enum class Kind { IMAGE, VIDEO, AUDIO, OTHER }

data class MFile(val uri: String, val name: String, val size: Long, val date: Long, val kind: Kind, val folder: String)

const val LARGE_BYTES = 100L * 1024 * 1024

/** المجموعة ملفات متطابقة تمامًا. الأقدم أولًا، وهو الذي يبقى افتراضيًا. */
data class DupGroup(val files: List<MFile>) {
    val wasted get() = files.drop(1).sumOf { it.size }
}

data class CleanScan(val images: List<DupGroup>, val videos: List<DupGroup>, val large: List<MFile>) {
    /** الملف الكبير المكرر يُحسب مرة واحدة. */
    val total: Long get() {
        val extra = (images + videos).flatMap { it.files.drop(1) }.associate { it.uri to it.size }
        return extra.values.sum() + large.filter { it.uri !in extra }.sumOf { it.size }
    }
}

/** يقارن الحجم، ثم بداية الملف، ثم الملف كاملًا؛ فلا يُعد ملفان مكررين إلا إذا تطابقا بايتًا ببايت. */
fun findDuplicates(files: List<MFile>, head: (MFile) -> String?, full: (MFile) -> String?): List<DupGroup> =
    files.groupBy { it.size }.values.filter { it.size > 1 }
        .flatMap { g -> g.groupBy(head).filterKeys { it != null }.values.filter { it.size > 1 } }
        .flatMap { g -> g.groupBy(full).filterKeys { it != null }.values.filter { it.size > 1 } }
        .map { g -> DupGroup(g.sortedWith(compareBy({ it.date }, { it.name.length }, { it.uri }))) }
        .sortedByDescending { it.wasted }

/** لا يسمح أبدًا بتحديد كل نسخ المجموعة: تبقى نسخة واحدة على الأقل. */
fun toggle(selected: Set<String>, file: MFile, group: DupGroup?): Set<String> {
    if (file.uri in selected) return selected - file.uri
    val next = selected + file.uri
    return if (group != null && group.files.all { it.uri in next }) selected else next
}

fun hashOf(input: InputStream, limit: Long = Long.MAX_VALUE): String {
    val md = MessageDigest.getInstance("SHA-256")
    val buf = ByteArray(64 * 1024)
    var left = limit
    while (left > 0) {
        val n = input.read(buf, 0, minOf(buf.size.toLong(), left).toInt())
        if (n <= 0) break
        md.update(buf, 0, n)
        left -= n
    }
    return md.digest().joinToString("") { "%02x".format(it) }
}

enum class MediaAccess { NONE, PARTIAL, MEDIA, ALL }

fun mediaPermissions(): Array<String> = when {
    Build.VERSION.SDK_INT >= 34 -> arrayOf(P.READ_MEDIA_IMAGES, P.READ_MEDIA_VIDEO, P.READ_MEDIA_VISUAL_USER_SELECTED)
    Build.VERSION.SDK_INT >= 33 -> arrayOf(P.READ_MEDIA_IMAGES, P.READ_MEDIA_VIDEO)
    Build.VERSION.SDK_INT >= 30 -> arrayOf(P.READ_EXTERNAL_STORAGE)
    else -> arrayOf(P.READ_EXTERNAL_STORAGE, P.WRITE_EXTERNAL_STORAGE)
}

fun mediaAccess(c: Context): MediaAccess {
    fun ok(p: String) = c.checkSelfPermission(p) == PackageManager.PERMISSION_GRANTED
    return when {
        Build.VERSION.SDK_INT >= 30 && Environment.isExternalStorageManager() -> MediaAccess.ALL
        Build.VERSION.SDK_INT >= 33 -> when {
            ok(P.READ_MEDIA_IMAGES) && ok(P.READ_MEDIA_VIDEO) -> MediaAccess.MEDIA
            ok(P.READ_MEDIA_IMAGES) || ok(P.READ_MEDIA_VIDEO) ||
                (Build.VERSION.SDK_INT >= 34 && ok(P.READ_MEDIA_VISUAL_USER_SELECTED)) -> MediaAccess.PARTIAL
            else -> MediaAccess.NONE
        }
        Build.VERSION.SDK_INT >= 30 -> if (ok(P.READ_EXTERNAL_STORAGE)) MediaAccess.MEDIA else MediaAccess.NONE
        else -> if (ok(P.READ_EXTERNAL_STORAGE) && ok(P.WRITE_EXTERNAL_STORAGE)) MediaAccess.ALL else MediaAccess.NONE
    }
}

@Suppress("DEPRECATION")
internal fun listFiles(c: Context): List<MFile> {
    val base = MediaStore.Files.getContentUri("external")
    val pathCol = if (Build.VERSION.SDK_INT >= 29) MediaStore.MediaColumns.RELATIVE_PATH else MediaStore.MediaColumns.DATA
    val cols = arrayOf("_id", MediaStore.MediaColumns.DISPLAY_NAME, MediaStore.MediaColumns.SIZE,
        MediaStore.MediaColumns.DATE_MODIFIED, MediaStore.Files.FileColumns.MEDIA_TYPE, pathCol)
    val out = ArrayList<MFile>()
    c.contentResolver.query(base, cols, "${MediaStore.MediaColumns.SIZE} > 0", null, null)?.use { q ->
        while (q.moveToNext()) {
            val id = q.getLong(0)
            val (kind, root) = when (q.getInt(4)) {
                MediaStore.Files.FileColumns.MEDIA_TYPE_IMAGE -> Kind.IMAGE to MediaStore.Images.Media.EXTERNAL_CONTENT_URI
                MediaStore.Files.FileColumns.MEDIA_TYPE_VIDEO -> Kind.VIDEO to MediaStore.Video.Media.EXTERNAL_CONTENT_URI
                MediaStore.Files.FileColumns.MEDIA_TYPE_AUDIO -> Kind.AUDIO to MediaStore.Audio.Media.EXTERNAL_CONTENT_URI
                else -> Kind.OTHER to base
            }
            val path = q.getString(5).orEmpty()
            val folder = if (Build.VERSION.SDK_INT >= 29) path.trimEnd('/') else path.substringBeforeLast('/').removePrefix("/storage/emulated/0/")
            out += MFile(ContentUris.withAppendedId(root, id).toString(), q.getString(1) ?: "بلا اسم", q.getLong(2), q.getLong(3), kind, folder)
        }
    }
    return out
}

fun scanClean(c: Context): CleanScan {
    val all = listFiles(c)
    val r = c.contentResolver
    fun hash(f: MFile, limit: Long) = runCatching { r.openInputStream(Uri.parse(f.uri))!!.use { hashOf(it, limit) } }.getOrNull()
    fun dups(k: Kind) = findDuplicates(all.filter { it.kind == k }, { hash(it, 64 * 1024) }, { hash(it, Long.MAX_VALUE) })
    return CleanScan(dups(Kind.IMAGE), dups(Kind.VIDEO), all.filter { it.size >= LARGE_BYTES }.sortedByDescending { it.size })
}

/** قبل الحذف مباشرة: يستبعد كل مجموعة لم تعد نسختها الباقية موجودة ومطابقة في الحجم. */
fun stillSafe(c: Context, selected: Set<String>, groups: List<DupGroup>): Set<String> {
    val unsafe = groups.filter { g ->
        g.files.any { it.uri in selected } && g.files.filter { it.uri !in selected }.none { k ->
            runCatching { c.contentResolver.openAssetFileDescriptor(Uri.parse(k.uri), "r")!!.use { it.length == k.size } }.getOrDefault(false)
        }
    }
    return selected - unsafe.flatMap { g -> g.files.map { it.uri } }.toSet()
}

val canTrash get() = Build.VERSION.SDK_INT >= 30

/** نقل ملفات غير الوسائط إلى السلة أو استعادتها، ويحتاج إذن الوصول إلى كل الملفات. */
fun setTrashed(r: ContentResolver, uri: String, trashed: Boolean): Boolean = Build.VERSION.SDK_INT >= 30 && runCatching {
    val args = Bundle().apply { putInt(MediaStore.QUERY_ARG_MATCH_TRASHED, MediaStore.MATCH_INCLUDE) }
    r.update(Uri.parse(uri), ContentValues().apply { put(MediaStore.MediaColumns.IS_TRASHED, if (trashed) 1 else 0) }, args) > 0
}.getOrDefault(false)

fun deleteNow(r: ContentResolver, uri: String): Boolean = runCatching { r.delete(Uri.parse(uri), null, null) > 0 }.getOrDefault(false)

/** سجل ما نقله بصمة إلى السلة فقط، حتى لا تُمس ملفات حذفتها تطبيقات أخرى. */
class TrashLog(c: Context) {
    private val r = c.contentResolver
    private val prefs = c.getSharedPreferences("trash", Context.MODE_PRIVATE)

    fun add(files: List<MFile>) = prefs.edit().apply {
        files.forEach { putString(it.uri, "${it.size}|${it.kind}|${it.name}") }
    }.apply()

    fun remove(uris: Collection<String>) = prefs.edit().apply { uris.forEach { remove(it) } }.apply()

    /** الموجود فعلًا في السلة الآن؛ ما استُعيد أو انتهت مدته يسقط من السجل. */
    fun list(): List<MFile> {
        if (Build.VERSION.SDK_INT < 30) return emptyList()
        val args = Bundle().apply { putInt(MediaStore.QUERY_ARG_MATCH_TRASHED, MediaStore.MATCH_ONLY) }
        val gone = ArrayList<String>()
        val out = prefs.all.mapNotNull { (uri, v) ->
            val p = (v as String).split("|", limit = 3)
            val there = runCatching { r.query(Uri.parse(uri), arrayOf("_id"), args, null)!!.use { it.moveToFirst() } }.getOrNull()
            if (there == false) gone += uri
            if (there == true) MFile(uri, p[2], p[0].toLong(), 0, Kind.valueOf(p[1]), "") else null
        }
        if (gone.isNotEmpty()) remove(gone)
        return out.sortedByDescending { it.size }
    }
}
