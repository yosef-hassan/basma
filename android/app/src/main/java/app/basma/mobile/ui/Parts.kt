package app.basma.mobile.ui

import android.util.LruCache
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Icon
import androidx.compose.material3.LocalTextStyle
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.core.graphics.drawable.toBitmap
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

private val CardShape = RoundedCornerShape(16.dp)

@Composable
fun Ic(name: String, tint: Color = LocalColors.current.text, size: Dp = 22.dp, desc: String? = null) =
    Icon(basmaIcon(name), desc, Modifier.size(size), tint)

@Composable
fun Tile(name: String, color: Color = LocalColors.current.a1) = Box(
    Modifier.size(38.dp).clip(RoundedCornerShape(11.dp)).background(color.copy(alpha = .15f)),
    contentAlignment = Alignment.Center,
) { Ic(name, color, 21.dp) }

@Composable
fun Mut(text: String, modifier: Modifier = Modifier, color: Color = LocalColors.current.mut) =
    Text(text, modifier, color = color, fontSize = 13.sp, lineHeight = 19.sp)

@Composable
fun Head(text: String, modifier: Modifier = Modifier) =
    Text(text, modifier.padding(top = 6.dp).semantics { heading() }, fontWeight = FontWeight.SemiBold, fontSize = 15.sp)

@Composable
fun Panel(modifier: Modifier = Modifier, onClick: (() -> Unit)? = null, border: Color = LocalColors.current.line, content: @Composable ColumnScope.() -> Unit) =
    Column(
        modifier.fillMaxWidth().clip(CardShape).background(LocalColors.current.card).border(1.dp, border, CardShape)
            .then(if (onClick != null) Modifier.clickable(role = Role.Button, onClick = onClick) else Modifier)
            .padding(14.dp),
        content = content,
    )

@Composable
fun RowLine(icon: @Composable () -> Unit, title: String, sub: String, modifier: Modifier = Modifier, end: @Composable () -> Unit = {}) =
    Row(modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        icon()
        Column(Modifier.weight(1f)) {
            Text(title, fontWeight = FontWeight.Medium, fontSize = 15.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Mut(sub)
        }
        end()
    }

@Composable
fun Badge(text: String, color: Color) = Text(
    text, Modifier.clip(CircleShape).background(color.copy(alpha = .15f)).padding(horizontal = 10.dp, vertical = 2.dp),
    color = color, fontSize = 12.sp, fontWeight = FontWeight.Medium,
)

@Composable
fun Bar(vararg parts: Pair<Float, Color>) = Row(
    Modifier.fillMaxWidth().padding(top = 8.dp).height(6.dp).clip(CircleShape).background(LocalColors.current.track),
) {
    parts.forEach { (f, color) -> if (f > .002f) Box(Modifier.fillMaxHeight().weight(f).background(color)) }
    val rest = 1f - parts.sumOf { it.first.toDouble() }.toFloat()
    if (rest > .002f) Spacer(Modifier.weight(rest))
}

@Composable
fun Btn(text: String, modifier: Modifier = Modifier, primary: Boolean = true, onClick: () -> Unit) {
    val c = LocalColors.current
    Box(
        modifier.heightIn(min = 48.dp).clip(CircleShape)
            .then(if (primary) Modifier.background(c.button) else Modifier.border(1.dp, c.line, CircleShape))
            .clickable(role = Role.Button, onClick = onClick).padding(horizontal = 18.dp, vertical = 10.dp),
        contentAlignment = Alignment.Center,
    ) { Text(text, color = if (primary) Color.White else c.text, fontWeight = FontWeight.Medium) }
}

@Composable
fun Chip(text: String, on: Boolean, icon: String? = null, onClick: () -> Unit) {
    val c = LocalColors.current
    Row(
        Modifier.heightIn(min = 44.dp).clip(CircleShape)
            .background(if (on) c.a1.copy(alpha = .16f) else c.card)
            .border(1.dp, if (on) c.a1 else c.line, CircleShape)
            .clickable(role = Role.Tab, onClick = onClick).padding(horizontal = 14.dp, vertical = 8.dp)
            .semantics { selected = on },
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(7.dp),
    ) {
        if (icon != null) Ic(icon, if (on) c.a1 else c.mut, 18.dp)
        Text(text, color = if (on) c.a1 else c.text, fontSize = 13.sp, fontWeight = FontWeight.Medium)
    }
}

@Composable
fun Screen(title: String, onBack: (() -> Unit)? = null, action: @Composable () -> Unit = {}, content: LazyListScope.() -> Unit) = Column(Modifier.fillMaxSize()) {
    Row(Modifier.fillMaxWidth().height(60.dp).padding(horizontal = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        if (onBack != null) Box(
            Modifier.size(48.dp).clip(CircleShape).clickable(role = Role.Button, onClick = onBack), Alignment.Center,
        ) { Ic("back", desc = "رجوع") } else Spacer(Modifier.width(8.dp))
        Text(title, Modifier.weight(1f).semantics { heading() }, fontSize = 20.sp, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
        action()
    }
    LazyColumn(
        Modifier.fillMaxSize(),
        contentPadding = PaddingValues(start = 16.dp, end = 16.dp, bottom = 20.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
        content = content,
    )
}

fun LazyListScope.loading(text: String) = item {
    Column(Modifier.fillMaxWidth().padding(top = 80.dp), Arrangement.spacedBy(14.dp), Alignment.CenterHorizontally) {
        CircularProgressIndicator(color = LocalColors.current.a1)
        Mut(text)
    }
}

private val iconCache = LruCache<String, ImageBitmap>(250)

@Composable
fun AppIcon(pkg: String?, fallback: String = "settings") {
    val ctx = LocalContext.current
    val bmp by produceState(pkg?.let { iconCache.get(it) }, pkg) {
        if (pkg != null && value == null) value = withContext(Dispatchers.IO) {
            runCatching { ctx.packageManager.getApplicationIcon(pkg).toBitmap(96, 96).asImageBitmap() }
                .getOrNull()?.also { iconCache.put(pkg, it) }
        }
    }
    val b = bmp
    if (b != null) Image(b, null, Modifier.size(38.dp).clip(RoundedCornerShape(10.dp)))
    else Tile(if (pkg == null) fallback else "apps")
}

fun Modifier.tap(onClick: () -> Unit) = clip(RoundedCornerShape(10.dp)).clickable(role = Role.Button, onClick = onClick)

@Composable
fun Switch(text: String, on: Boolean, set: (Boolean) -> Unit) {
    val c = LocalColors.current
    Row(
        Modifier.fillMaxWidth().heightIn(min = 48.dp).toggleable(on, role = Role.Switch, onValueChange = set),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(text, Modifier.weight(1f), fontWeight = FontWeight.Medium)
        androidx.compose.material3.Switch(on, null, colors = SwitchDefaults.colors(checkedTrackColor = c.button, checkedThumbColor = Color.White, uncheckedTrackColor = Color.Transparent, uncheckedThumbColor = c.mut.copy(alpha = .75f), uncheckedBorderColor = c.mut.copy(alpha = .6f)))
    }
}

@Composable
fun Secret(value: String, label: String, onDone: () -> Unit, onChange: (String) -> Unit) {
    val c = LocalColors.current
    var show by remember { mutableStateOf(false) }
    OutlinedTextField(
        value, onChange, Modifier.fillMaxWidth(), singleLine = true, textStyle = LocalTextStyle.current,
        label = { Text(label, color = c.mut) },
        visualTransformation = if (show) VisualTransformation.None else PasswordVisualTransformation(),
        keyboardOptions = KeyboardOptions(autoCorrectEnabled = false, keyboardType = KeyboardType.Password, imeAction = ImeAction.Done),
        keyboardActions = KeyboardActions { onDone() },
        trailingIcon = { Box(Modifier.size(48.dp).clip(CircleShape).clickable(role = Role.Button) { show = !show }, Alignment.Center) { Ic(if (show) "hidden" else "eye", c.mut, desc = if (show) "إخفاء" else "إظهار") } },
        shape = RoundedCornerShape(14.dp),
        colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = c.a1, unfocusedBorderColor = c.mut, focusedContainerColor = c.card, unfocusedContainerColor = c.card),
    )
}

@Composable
fun Ask(title: String, text: String, yes: String, cancel: () -> Unit, no: String = "إلغاء", ok: () -> Unit) = Dialog(cancel) {
    Panel {
        Text(title, fontSize = 17.sp, fontWeight = FontWeight.SemiBold)
        Mut(text, Modifier.padding(vertical = 10.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Btn(yes, Modifier.weight(1f), onClick = ok)
            Btn(no, Modifier.weight(1f), primary = false, onClick = cancel)
        }
    }
}
