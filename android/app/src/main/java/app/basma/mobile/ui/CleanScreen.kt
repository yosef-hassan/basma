package app.basma.mobile.ui

import android.app.Activity
import android.graphics.BitmapFactory
import android.net.Uri
import android.os.Build
import android.provider.MediaStore
import android.provider.Settings
import android.util.Size
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.IntentSenderRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CheckboxDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.basma.mobile.data.*
import app.basma.mobile.openSettings
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

private enum class View(val title: String) { MAIN("التنظيف"), IMAGES("الصور المكررة"), VIDEOS("الفيديوهات المكررة"), LARGE("الملفات الكبيرة"), TRASH("سلة بصمة") }
private enum class Act { TRASH, RESTORE, DELETE }
private class Pending(val act: Act, val files: List<MFile>)

private const val BATCH = 1000

@Composable
fun CleanScreen(tick: Int) {
    val ctx = LocalContext.current
    val c = LocalColors.current
    val scope = rememberCoroutineScope()
    val log = remember { TrashLog(ctx) }
    var view by remember { mutableStateOf(View.MAIN) }
    var access by remember { mutableStateOf(mediaAccess(ctx)) }
    var scan by remember { mutableStateOf<CleanScan?>(null) }
    var scanning by remember { mutableStateOf(false) }
    var trash by remember { mutableStateOf<List<MFile>>(emptyList()) }
    var picked by remember { mutableStateOf(emptySet<String>()) }
    var pending by remember { mutableStateOf<Pending?>(null) }
    var ask by remember { mutableStateOf<Pending?>(null) }

    suspend fun reload(rescan: Boolean) {
        trash = withContext(Dispatchers.IO) { log.list() }
        if (rescan && scan != null) { scanning = true; scan = withContext(Dispatchers.IO) { scanClean(ctx) }; scanning = false }
    }
    LaunchedEffect(tick) { access = mediaAccess(ctx); reload(false) }

    suspend fun finish(p: Pending, done: List<MFile>) {
        val uris = done.map { it.uri }
        when (p.act) { Act.TRASH -> if (canTrash) log.add(done); else -> log.remove(uris) }
        picked = emptySet()
        val failed = p.files.size - done.size
        val msg = when {
            done.isEmpty() -> "لم يتغير أي ملف"
            p.act == Act.TRASH && canTrash -> "نُقل إلى السلة: ${done.size}"
            p.act == Act.RESTORE -> "استُعيد: ${done.size}"
            else -> "حُذف نهائيًا: ${done.size}"
        } + if (failed > 0 && done.isNotEmpty()) " · تعذّر: $failed" else ""
        Toast.makeText(ctx, msg, Toast.LENGTH_LONG).show()
        reload(true)
    }

    // ملفات الوسائط يؤكدها أندرويد بنافذته، وغيرها ينفذه بصمة مباشرة بعد نافذة التأكيد
    fun direct(p: Pending, files: List<MFile>) = files.filter {
        when (p.act) {
            Act.TRASH -> if (canTrash) setTrashed(ctx.contentResolver, it.uri, true) else deleteNow(ctx.contentResolver, it.uri)
            Act.RESTORE -> setTrashed(ctx.contentResolver, it.uri, false)
            Act.DELETE -> deleteNow(ctx.contentResolver, it.uri)
        }
    }
    val system = rememberLauncherForActivityResult(ActivityResultContracts.StartIntentSenderForResult()) { r ->
        val p = pending ?: return@rememberLauncherForActivityResult
        pending = null
        if (r.resultCode == Activity.RESULT_OK) scope.launch {
            val media = p.files.filter { it.kind != Kind.OTHER }
            val rest = withContext(Dispatchers.IO) { direct(p, p.files.filter { it.kind == Kind.OTHER }) }
            finish(p, media + rest)
        }
    }
    fun run(p: Pending) {
        val media = p.files.filter { it.kind != Kind.OTHER }
        if (Build.VERSION.SDK_INT >= 30 && media.isNotEmpty()) {
            val uris = media.map { Uri.parse(it.uri) }
            val req = when (p.act) {
                Act.TRASH -> MediaStore.createTrashRequest(ctx.contentResolver, uris, true)
                Act.RESTORE -> MediaStore.createTrashRequest(ctx.contentResolver, uris, false)
                Act.DELETE -> MediaStore.createDeleteRequest(ctx.contentResolver, uris)
            }
            pending = p
            system.launch(IntentSenderRequest.Builder(req.intentSender).build())
        } else scope.launch { finish(p, withContext(Dispatchers.IO) { direct(p, p.files) }) }
    }
    fun begin(act: Act, files: List<MFile>) = scope.launch {
        if (files.isEmpty()) return@launch
        val s = scan
        val safe = if (act == Act.TRASH && s != null) withContext(Dispatchers.IO) { stillSafe(ctx, files.map { it.uri }.toSet(), s.images + s.videos) } else null
        val p = Pending(act, files.filter { safe == null || it.uri in safe }.take(BATCH))
        if (p.files.isEmpty()) { Toast.makeText(ctx, "تغيّرت الملفات. أعد الفحص.", Toast.LENGTH_LONG).show(); return@launch }
        val needsOurs = !canTrash || (act != Act.RESTORE && p.files.any { it.kind == Kind.OTHER })
        if (needsOurs) ask = p else run(p)
    }

    val request = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        access = mediaAccess(ctx)
        if (access == MediaAccess.NONE) ctx.openSettings(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, ctx.packageName)
    }
    val startScan: () -> Unit = {
        if (!scanning) scope.launch { scanning = true; scan = withContext(Dispatchers.IO) { scanClean(ctx) }; scanning = false }
    }
    val back = { view = View.MAIN; picked = emptySet() }
    androidx.activity.compose.BackHandler(view != View.MAIN) { back() }

    ask?.let { p ->
        val forever = p.act == Act.DELETE || !canTrash
        Ask(
            if (forever) "حذف نهائي؟" else "نقل إلى السلة؟",
            "الملفات: ${p.files.size} · ${fmtSize(p.files.sumOf { it.size })}\n" + if (forever) "لا يمكن استعادتها بعد الحذف." else "تبقى في السلة 30 يومًا ثم يحذفها أندرويد.",
            if (forever) "حذف نهائي" else "نقل إلى السلة", { ask = null },
        ) { ask = null; run(p) }
    }

    val s = scan
    val groups = when (view) { View.IMAGES -> s?.images; View.VIDEOS -> s?.videos; else -> null }.orEmpty()
    val listed = when (view) { View.IMAGES, View.VIDEOS -> groups.flatMap { it.files }; View.LARGE -> s?.large.orEmpty(); View.TRASH -> trash; View.MAIN -> emptyList() }
    val chosen = listed.filter { it.uri in picked }

    Column(Modifier.fillMaxSize()) {
        Box(Modifier.weight(1f)) {
            Screen(view.title, if (view == View.MAIN) null else back) {
                when (view) {
                    View.MAIN -> {
                        if (access == MediaAccess.NONE) {
                            item {
                                Panel {
                                    RowLine({ Tile("photo") }, "إذن مطلوب", "للبحث عن الصور والفيديوهات المكررة، يحتاج بصمة إلى قراءتها على جوالك.")
                                    Btn("السماح بالقراءة", Modifier.fillMaxWidth().padding(top = 12.dp)) { request.launch(mediaPermissions()) }
                                }
                            }
                        } else if (scanning) loading("جارٍ مقارنة الملفات")
                        else if (s == null) item {
                            Panel {
                                RowLine({ Tile("search") }, "فحص الملفات", "يبحث عن الملفات المتطابقة تمامًا وما يزيد على 100 م.ب. لا يُحذف شيء قبل مراجعتك.")
                                Btn("بدء الفحص", Modifier.fillMaxWidth().padding(top = 12.dp), onClick = startScan)
                            }
                        } else {
                            item {
                                Column(Modifier.fillMaxWidth().padding(vertical = 10.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                                    Text(fmtSize(s.total), fontSize = 34.sp, lineHeight = 42.sp, fontWeight = FontWeight.SemiBold)
                                    Mut("حجم النسخ الزائدة والملفات الكبيرة")
                                }
                            }
                            fun entry(v: View, icon: String, count: Int, size: Long) = item {
                                Panel(onClick = if (count > 0) ({ view = v }) else null) {
                                    RowLine({ Tile(icon) }, v.title, if (count == 0) "لا يوجد" else "الملفات: $count · ${fmtSize(size)}") {
                                        if (count > 0) Ic("chev", c.mut) else Ic("check", c.green)
                                    }
                                }
                            }
                            entry(View.IMAGES, "photo", s.images.sumOf { it.files.size - 1 }, s.images.sumOf { it.wasted })
                            entry(View.VIDEOS, "video", s.videos.sumOf { it.files.size - 1 }, s.videos.sumOf { it.wasted })
                            entry(View.LARGE, "bigfile", s.large.size, s.large.sumOf { it.size })
                            item { Btn("إعادة الفحص", Modifier.fillMaxWidth(), primary = false, onClick = startScan) }
                        }
                        if (trash.isNotEmpty() && !scanning) item {
                            Panel(onClick = { view = View.TRASH }) {
                                RowLine({ Tile("trash", c.amber) }, View.TRASH.title, "الملفات: ${trash.size} · ${fmtSize(trash.sumOf { it.size })}") { Ic("chev", c.mut) }
                                Mut("ما زالت تشغل مساحة حتى تُحذف نهائيًا.", Modifier.padding(top = 6.dp))
                            }
                        }
                        if (access == MediaAccess.PARTIAL && !scanning) item {
                            Panel(onClick = { ctx.openSettings(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, ctx.packageName) }) {
                                RowLine({ Tile("alert", c.amber) }, "الوصول جزئي", "يرى بصمة الصور التي اخترتها فقط. اسمح بالكل من الإعدادات ليكتمل الفحص.")
                            }
                        }
                        if (access == MediaAccess.MEDIA && Build.VERSION.SDK_INT >= 30 && !scanning) item {
                            Panel(onClick = { ctx.openSettings(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION, ctx.packageName) }) {
                                RowLine({ Tile("bigfile") }, "ملفات أخرى كبيرة", "اختياري: اسمح بالوصول إلى كل الملفات ليشمل الفحص التنزيلات والملفات المضغوطة.") { Ic("chev", c.mut) }
                            }
                        }
                    }
                    View.IMAGES, View.VIDEOS -> {
                        item { Mut("الملفات في كل مجموعة متطابقة تمامًا. تبقى نسخة واحدة على الأقل دائمًا.") }
                        if (groups.isEmpty()) item { Mut("لا توجد نسخ مكررة.") }
                        items(groups, key = { it.files[0].uri }) { g ->
                            Panel {
                                g.files.forEach { f ->
                                    FileRow(f, f.uri in picked, if (f.uri !in picked) "تبقى" else null) { picked = toggle(picked, f, g) }
                                }
                            }
                        }
                    }
                    View.LARGE -> {
                        item { Mut("ملفات يزيد حجمها على 100 م.ب. حدّد ما لا تحتاج إليه.") }
                        if (listed.isEmpty()) item { Mut("لا توجد ملفات كبيرة.") }
                        items(listed, key = { it.uri }) { f ->
                            // نسخة كبيرة مكررة تخضع لقاعدة بقاء نسخة واحدة نفسها
                            val g = (s!!.images + s.videos).find { g -> g.files.any { it.uri == f.uri } }
                            Panel { FileRow(f, f.uri in picked) { picked = toggle(picked, f, g) } }
                        }
                    }
                    View.TRASH -> {
                        item { Mut("تظهر هنا الملفات التي نقلها بصمة فقط. يحذفها أندرويد بعد 30 يومًا من نقلها.") }
                        if (listed.isEmpty()) item { Mut("السلة فارغة.") }
                        items(listed, key = { it.uri }) { f -> Panel { FileRow(f, f.uri in picked) { picked = toggle(picked, f, null) } } }
                    }
                }
            }
        }
        if (view != View.MAIN && listed.isNotEmpty()) Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 10.dp), Arrangement.spacedBy(8.dp), Alignment.CenterVertically) {
            val w = Modifier.weight(1f)
            when {
                view == View.TRASH -> {
                    val target = chosen.ifEmpty { listed }
                    val suffix = if (chosen.isEmpty()) "الكل" else "${chosen.size}"
                    Btn("استعادة $suffix", w) { begin(Act.RESTORE, target) }
                    Btn("حذف نهائي $suffix", w, primary = false) { begin(Act.DELETE, target) }
                }
                chosen.isEmpty() && groups.isNotEmpty() -> Btn("تحديد النسخ الزائدة", w) { picked = groups.flatMap { g -> g.files.drop(1).map { it.uri } }.toSet() }
                chosen.isEmpty() -> Mut("لم تحدد أي ملف", w)
                else -> {
                    Btn(if (canTrash) "نقل إلى السلة · ${fmtSize(chosen.sumOf { it.size })}" else "حذف · ${fmtSize(chosen.sumOf { it.size })}", w) { begin(Act.TRASH, chosen) }
                    Btn("إلغاء", primary = false) { picked = emptySet() }
                }
            }
        }
    }
}

@Composable
private fun FileRow(f: MFile, on: Boolean, tag: String? = null, onClick: () -> Unit) {
    val c = LocalColors.current
    Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).clickable(role = Role.Checkbox, onClick = onClick).padding(vertical = 5.dp),
        Arrangement.spacedBy(10.dp), Alignment.CenterVertically,
    ) {
        Thumb(f)
        Column(Modifier.weight(1f)) {
            Text(f.name, maxLines = 1, overflow = androidx.compose.ui.text.style.TextOverflow.MiddleEllipsis, fontWeight = FontWeight.Medium)
            Mut(listOf(fmtSize(f.size), f.folder).filter { it.isNotBlank() }.joinToString(" · "))
        }
        if (tag != null) Badge(tag, c.green)
        Checkbox(on, null, colors = CheckboxDefaults.colors(checkedColor = c.button, uncheckedColor = c.mut))
    }
}

@Composable
private fun Thumb(f: MFile) {
    val ctx = LocalContext.current
    val bmp by produceState<ImageBitmap?>(null, f.uri) {
        if (f.kind == Kind.IMAGE || f.kind == Kind.VIDEO) value = withContext(Dispatchers.IO) {
            runCatching {
                val r = ctx.contentResolver
                if (Build.VERSION.SDK_INT >= 29) r.loadThumbnail(Uri.parse(f.uri), Size(144, 144), null).asImageBitmap()
                else r.openInputStream(Uri.parse(f.uri)).use { BitmapFactory.decodeStream(it, null, BitmapFactory.Options().apply { inSampleSize = 16 }) }?.asImageBitmap()
            }.getOrNull()
        }
    }
    val b = bmp
    if (b != null) Image(b, null, Modifier.size(48.dp).clip(RoundedCornerShape(10.dp)), contentScale = ContentScale.Crop)
    else Tile(when (f.kind) { Kind.IMAGE -> "photo"; Kind.VIDEO -> "video"; else -> "file" })
}
