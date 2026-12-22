"""يبني دليل استخدام بصمة بصيغة PDF: صفحات HTML بهوية البرنامج ثم طباعتها عبر Edge."""
import json, pathlib, re, subprocess, sys, tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
UI = ROOT / "basma" / "ui"
OUT = ROOT / "docs" / "دليل-بصمة.pdf"
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
VERSION = re.search(r'VERSION\s*=\s*"([^"]+)"', (ROOT / "basma/server.py").read_text("utf-8"))[1]

src = (UI / "app.js").read_text("utf-8")
obj = src[src.index("const ICONS = ") + 14:]
obj = obj[:obj.index("\n};") + 2]
ICONS = json.loads(subprocess.run(["node", "-e", f"console.log(JSON.stringify({obj}))"],
                                  capture_output=True, encoding="utf-8", check=True).stdout)
LOGO = (UI / "logo.svg").read_text("utf-8")

V, C, O, G, P, S, R = "#6d4dff", "#0fa5c4", "#e08a0b", "#12a573", "#8b6cf0", "#5f6690", "#e0457b"


def ic(n): return f'<svg class="i" viewBox="0 0 24 24">{ICONS[n]}</svg>'
def tile(n, h, cls=""): return f'<span class="t {cls}" style="--h:{h}">{ic(n)}</span>'
def card(n, h, title, text, tag=""):
    return f'<div class="card" style="--h:{h}">{tile(n, h)}<div><b>{title}</b>{tag}<p>{text}</p></div></div>'
def cards(*c, cols=2): return f'<div class="cards c{cols}">{"".join(c)}</div>'
def steps(*s): return '<ol class="steps">' + "".join(f"<li><div>{x}</div></li>" for x in s) + "</ol>"
def note(kind, icon, text): return f'<div class="note {kind}">{ic(icon)}<div>{text}</div></div>'
def table(head, rows, cls=""):
    return (f'<table class="{cls}"><thead><tr>' + "".join(f"<th>{h}</th>" for h in head) + "</tr></thead><tbody>"
            + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</tbody></table>")
YES = '<span class="tag good">نعم</span>'
NO = '<span class="tag bad">لا</span>'
def nm(n, h, t): return f'<span class="nm">{tile(n, h, "s")}<b>{t}</b></span>'

PAGES = [
 ("download", V, "البدء", "التثبيت والتحديث والتشغيل في الخلفية", f"""
 <h2>تثبيت بصمة</h2>
 {steps('نزّل ملف التثبيت من <a href="https://github.com/yosef-hassan/basma/releases">صفحة الإصدارات</a> ثم شغّله.',
        'وافق على طلب صلاحيات المسؤول من ويندوز.',
        'اختر «تشغيل بصمة في الخلفية عند بدء ويندوز» إذا أردت الإشعارات وحماية التنزيلات باستمرار.',
        'بعد انتهاء التثبيت، افتح بصمة. تظهر نتيجة الفحص الأول في شاشة «حالة جهازك».')}
 {note("info", "windows", "<b>المتطلبات:</b> ويندوز 10 (الإصدار 1809) أو أحدث، بنظام 64 بت.")}
 <h2>بعد التثبيت</h2>
 {cards(card("update", V, "التحديث", "يتحقق بصمة من الإصدارات الجديدة عند كل تشغيل. للتحقق يدوياً، افتح «الإعدادات» ثم انقر «التحقق من وجود تحديثات»."),
        card("shield", P, "صلاحيات المسؤول", "تعمل معظم الشاشات دونها. تطلبها بعض الإجراءات فقط، مثل تنظيف ملفات ويندوز المؤقتة وإصلاح النظام."),
        card("moon", S, "التشغيل في الخلفية", "عند تفعيله، يبقى بصمة بجانب الساعة بعد إغلاق نافذته."),
        card("x", R, "إيقاف بصمة تماماً", "انقر أيقونته بجانب الساعة بالزر الأيمن، ثم اختر «إنهاء بصمة»."))}
 """),
 ("organize", V, "القائمة الجانبية", "أين تجد كل شاشة في بصمة", f"""
 <p class="lead">جُمعت الشاشات تحت عناوين حسب المهمة. انقر العنوان لتظهر شاشاته، ويُغلق العنوان المفتوح قبله.</p>
 {table(["العنوان", "الشاشات"], [
   [nm("desktop", V, "الجهاز"), "صحة الجهاز، الأداء، البطارية والحرارة، إصلاح النظام، ما الذي تغيّر"],
   [nm("sparkles", C, "التنظيف"), "ملفات مؤقتة، ملفات مكررة، ملفات النظام"],
   [nm("pie", O, "المساحة"), "محلل المساحة، ملفات كبيرة، الضاغط، منظم الملفات"],
   [nm("apps", G, "البرامج"), "البرامج المثبتة، برامج غير مرغوبة، بدء التشغيل، تحديثات البرامج"],
   [nm("globe", C, "الشبكة"), "فحص الإنترنت، مراقب الاتصالات، الأجهزة على الشبكة"],
   [nm("shield", P, "الحماية"), "الأمان، حماية التنزيلات، الذواكر الخارجية، درع الفدية"],
   [nm("lock", R, "الخصوصية"), "آثار النشاط، الكاميرا والميكروفون، خزنة الملفات، كلمات المرور المسرّبة، الحذف النهائي"],
   [nm("history", O, "النسخ والاستعادة"), "النسخ الاحتياطي، نقاط الاستعادة، السجل"],
   [nm("calendar", S, "المهام التلقائية"), "وضع الألعاب، التنظيف المجدول"]], "nav")}
 <p>تفتح «حالة جهازك» و«الإعدادات» مباشرة من القائمة.</p>
 {note("info", "bell", "يظهر رقم بجانب الشاشة عند وجود ما يتطلب الانتباه فيها. إذا كان عنوانها مغلقاً، يظهر الرقم على العنوان نفسه.")}
 """),
 ("gauge", V, "حالة الجهاز", "الصحة والأداء والبطارية وإصلاح النظام", f"""
 <p class="lead">ابدأ من شاشة «حالة جهازك». تعطي الجهاز تقييماً من 100، وتعرض ما يتطلب الانتباه مع زر ينقلك إلى معالجته.</p>
 {cards(card("heart", R, "صحة الجهاز", "راجع حالة الأقراص وبرامج التشغيل والمواصفات، وانسخ المواصفات عند الحاجة."),
        card("activity", V, "الأداء", "تابع المعالج والذاكرة والأقراص والشبكة لحظياً، وأنهِ البرامج التي لا تستجيب."),
        card("battery", G, "البطارية والحرارة", "اعرف صحة البطارية ودرجات الحرارة. يمكن تفعيل تنبيه عند تجاوز 90 درجة لأكثر من 3 دقائق."),
        card("undo", S, "نقاط الاستعادة", "أنشئ نقطة ترجع إليها إذا حدثت مشكلة بعد تغيير في النظام."))}
 <h2>ما الذي تغيّر</h2>
 <p>يأخذ بصمة لقطة يومية من البرامج وبدء التشغيل والمساحة، ثم يعرض الفرق بينها. استخدم الشاشة إذا أصبح الجهاز أبطأ أو نقصت المساحة فجأة.</p>
 {note("info", "diff", "تظهر التغييرات بعد أخذ لقطتين على الأقل. لأخذ لقطة فوراً، انقر «أخذ لقطة الآن».")}
 <h2>إصلاح ملفات ويندوز</h2>
 {steps('افتح «إصلاح النظام» وانقر «بدء الفحص والإصلاح».',
        'وافق على طلب صلاحيات المسؤول. ينشئ بصمة نقطة استعادة قبل البدء.',
        'انتظر من 10 إلى 30 دقيقة، ولا تطفئ الجهاز أثناء الإصلاح.')}
 {note("warn", "alert", "<b>قبل الرجوع إلى نقطة استعادة:</b> احفظ عملك، لأن الجهاز سيُعاد تشغيله. لا تتأثر ملفاتك الشخصية، لكن البرامج المثبتة بعد تاريخ النقطة تُزال.")}
 """),
 ("sparkles", C, "التنظيف والمساحة", "حذف ما لا تحتاجه ومعرفة ما يملأ القرص", f"""
 <p class="lead">إذا امتلأ القرص، فابدأ بالملفات المؤقتة، ثم افتح محلل المساحة لمعرفة ما يستهلك الباقي.</p>
 {table(["الشاشة", "الاستخدام", "التراجع"], [
   [nm("sparkles", C, "ملفات مؤقتة"), "حذف مخلفات البرامج والمتصفحات وتقارير الأعطال", NO],
   [nm("copy", C, "ملفات مكررة"), "العثور على الملفات المتطابقة تماماً واختيار ما يُحذف منها", YES],
   [nm("db", C, "ملفات النظام"), "حذف العناصر الكبيرة، مثل ملف السبات وإصدار ويندوز السابق", NO],
   [nm("eye", C, "آثار النشاط"), "مسح آثار النشاط، والتحكم في البيانات التي يجمعها ويندوز", '<span class="tag bad">لا، لمسح الآثار</span>'],
   [nm("pie", O, "محلل المساحة"), "عرض توزيع المساحة على المجلدات والدخول إليها", YES],
   [nm("bigfile", O, "ملفات كبيرة"), "عرض أكبر الملفات، والقديمة منها، والمجلدات الفارغة", YES],
   [nm("compress", O, "الضاغط"), "تقليل حجم الصور والفيديو مع نقل الأصل إلى سلة المحذوفات", YES],
   [nm("organize", O, "منظم الملفات"), "ترتيب ملفات مجلد حسب النوع أو التاريخ، مع معاينة أولاً", YES]], "w3")}
 {note("info", "history", "تتم الاستعادة من «السجل»، ولا تعمل للملفات المنقولة إلى سلة المحذوفات بعد إفراغها.")}
 <h2>حذف الملفات المكررة</h2>
 {steps('افتح «ملفات مكررة» وحدد المواقع وأنواع الملفات، ثم ابدأ الفحص.',
        'راجع كل مجموعة وحدد النسخ التي لا تحتاجها.',
        'انقلها إلى سلة المحذوفات، أو إلى مجلد المراجعة إذا لم تكن متأكداً.')}
 """),
 ("apps", G, "البرامج والإضافات", "الإزالة وبدء التشغيل والتحديثات وإضافات المتصفحات", f"""
 {cards(card("apps", G, "البرامج المثبتة", "تفتح أداة إزالة البرنامج، ثم تبحث عن الآثار المتبقية وتعرضها عليك قبل حذفها."),
        card("rocket", G, "بدء التشغيل", "تعطّل البرامج التي تعمل مع ويندوز دون حذفها. اترك برامج الحماية والصوت ولوحة اللمس مفعّلة."),
        card("refresh", G, "تحديثات البرامج", "تحدّث برنامجاً واحداً أو كل ما تحدده. أغلق البرنامج قبل تحديثه."),
        card("ban", R, "برامج غير مرغوبة", "تكشف البرامج والإضافات المعروفة بالإعلانات أو جمع البيانات."))}
 <h2>إيقاف إضافة متصفح مشبوهة</h2>
 <p>تجد الإضافات في شاشة «برامج غير مرغوبة»، ولكل منها خياران:</p>
 {table(["", "تعطيل", "إزالة"], [
   ["<b>النتيجة</b>", "تتوقف الإضافة وتبقى ملفاتها", "تُنقل ملفاتها إلى سلة المحذوفات"],
   ["<b>المتصفحات</b>", "Chrome وEdge وBrave", "المتصفحات التي تظهر إضافاتها في الشاشة"],
   ["<b>قبل البدء</b>", "لا يلزم شيء", "أغلق نوافذ المتصفح"],
   ["<b>العودة عنها</b>", "أعد تفعيلها من بصمة", "ثبّتها من جديد بعد إلغاء حظرها"]], "cmp")}
 {note("info", "globe", "قد يعرض المتصفح عبارة «تتم إدارته بواسطة مؤسستك» ما دامت إضافة محظورة. هذا متوقع، وتختفي العبارة عند إلغاء آخر حظر إذا لم توجد سياسات أخرى.")}
 """),
 ("shield", P, "الأمان والحذف النهائي", "فحص التهديدات وحماية التنزيلات ومحو الملفات", f"""
 {cards(card("shield", P, "الأمان", "يعرض حالة الحماية، ويشغّل فحصاً سريعاً أو كاملاً أو لمجلد. يعتمد على Microsoft Defender ولا يحل محله."),
        card("dlshield", P, "حماية التنزيلات", "تفحص البرامج والملفات المضغوطة ومستندات الماكرو بعد تنزيلها، ما دام بصمة يعمل."))}
 <h2>حذف ملف نهائياً</h2>
 {note("bad", "alert", "<b>لا يمكن التراجع عن الحذف النهائي.</b> يكتب بصمة فوق محتوى الملف ثم يحذفه دون المرور بسلة المحذوفات.")}
 {steps('افتح «الحذف النهائي» وأضف الملفات أو المجلدات.',
        'راجع القائمة، وأزل منها ما أضفته بالخطأ.',
        'انقر «حذف نهائي» واكتب كلمة «حذف» للتأكيد.',
        'راجع النتيجة لمعرفة ما حُذف وما تعذّر حذفه.')}
 {table(["نوع القرص", "مستوى المحو", "السبب"], [
   ["<b>HDD</b>", '<span class="tag good">قوي</span>', "يُكتب فوق المحتوى في موقعه"],
   ["<b>SSD والذواكر الخارجية</b>", '<span class="tag warn">جيد دون ضمان كامل</span>', "قد يحتفظ القرص بنسخة قديمة داخلياً"]], "disk")}
 <p>على أقراص SSD، فعّل خيار TRIM، واستخدم تشفير BitLocker للملفات الحساسة.</p>
 {note("info", "copy", "لا يحذف بصمة النسخ الموجودة في OneDrive أو نقاط الاستعادة أو محفوظات الملفات.")}
 """),
 ("umbrella", R, "الفدية والذواكر الخارجية", "حماية المجلدات وفحص ذاكرة USB عند توصيلها", f"""
 <h2>درع الفدية</h2>
 <p>تشفّر برامج الفدية الملفات وتطلب مالاً لفكها. يمنع الدرع البرامج غير الموثوقة من تعديل المجلدات المحمية، عبر Microsoft Defender.</p>
 {steps('افتح «درع الفدية» وفعّل «حماية المجلدات»، ثم وافق على طلب المسؤول.',
        'أضف مجلداتك المهمة. المستندات والصور وسطح المكتب محمية تلقائياً.',
        'إذا مُنع برنامج تعرفه من الحفظ، فابحث عنه في قائمة المحاولات وانقر «السماح له».')}
 {note("warn", "alert", "لا تسمح لبرنامج لا تعرفه. السماح يشمل كل المجلدات المحمية.")}
 {note("info", "shield", "يعمل الدرع فقط عندما يكون Microsoft Defender برنامج الحماية الأساسي.")}
 <h2>الذواكر الخارجية</h2>
 <p>يفحص بصمة كل ذاكرة عند توصيلها ما دام يعمل، ويعرض ما وجده:</p>
 {table(["النتيجة", "المعنى", "الإجراء"], [
   ["<b>اختصار مزيف</b>", "ملف يشبه مجلداتك لكنه يشغّل أوامر", "«نقل إلى الحجر»"],
   ["<b>تشغيل تلقائي</b>", "ملف autorun.inf يطلب تشغيل برنامج", "«نقل إلى الحجر»"],
   ["<b>عناصر مخفية</b>", "ملفات ربما أخفاها برنامج ضار", "«إظهارها»"],
   ["<b>تهديد</b>", "ملف ضار اكتشفه Microsoft Defender", "متابعته من شاشة «الأمان»"]], "cmp")}
 <p>الحجر مكان معزول لا تعمل الملفات منه، ويمكنك إرجاعها أو حذفها.</p>
 """),
 ("lock", P, "خزنة الملفات", "تشفير الملفات المهمة وفتحها بكلمة مرور", f"""
 <p class="lead">الخزنة مجلد مشفّر بمعيار AES-256. لا يمكن قراءة ملفاتها خارج بصمة، حتى لو نُقلت إلى جهاز آخر.</p>
 <h2>إنشاء الخزنة</h2>
 {steps('افتح «خزنة الملفات» واكتب كلمة مرور من 10 أحرف أو أكثر. الأفضل ثلاث كلمات غير مترابطة.',
        'غيّر مكان الحفظ إذا أردت، ثم انقر «إنشاء الخزنة».',
        'احفظ مفتاح الاسترداد على ورقة أو ذاكرة خارجية. يُعرض مرة واحدة فقط.')}
 {note("bad", "alert", "<b>احفظ مفتاح الاسترداد خارج الجهاز.</b> إذا فقدت كلمة المرور والمفتاح ولم يكن Windows Hello مفعّلاً، فلا يمكن استعادة الملفات.")}
 <h2>استخدام الملفات</h2>
 {table(["الإجراء", "الطريقة"], [
   ["<b>إضافة ملفات</b>", "اسحبها إلى الخزنة، أو انقر «اختيار ملفات» أو «اختيار مجلد»"],
   ["<b>تعديل ملف</b>", "انقر «فتح» وعدّل الملف واحفظه، ثم انقر «حفظ وإغلاق» في بصمة"],
   ["<b>إخراج ملفات</b>", "حددها وانقر «إخراج»، ثم اختر المجلد. تكون النسخة المُخرجة غير مشفّرة"],
   ["<b>حذف ملفات</b>", "حددها وانقر «حذف». لا يمكن التراجع عن ذلك"],
   ["<b>قفل الخزنة</b>", "انقر «قفل الآن» عند الانتهاء"]], "cmp")}
 {note("warn", "shred", "يمحو بصمة الملف الأصلي بعد التأكد من سلامة النسخة المشفّرة. لإبقائه، ألغِ تحديد خيار المحو عند الإضافة. قد تبقى نسخ سابقة منه في OneDrive أو نقاط الاستعادة.")}
 """),
 ("finger", V, "حماية الخزنة", "القفل التلقائي وطرق الفتح والنسخة الاحتياطية", f"""
 <p class="lead">بعد فتح الخزنة، تجد هذه الخيارات أسفل شاشتها تحت عنوان «الحماية».</p>
 {cards(card("lock", P, "القفل التلقائي", "بعد دقيقة أو 5 أو 15 أو 30 دقيقة دون استخدام. تُقفل الخزنة أيضاً عند قفل ويندوز أو سكون الجهاز أو إغلاق بصمة."),
        card("finger", V, "Windows Hello", "افتح الخزنة ببصمة الإصبع أو الوجه أو رمز PIN. يعمل على هذا الجهاز فقط."),
        card("drive", O, "ملف مفتاح", "لا تُفتح الخزنة بكلمة المرور إلا عند وصل الذاكرة الخارجية التي تحتوي على الملف."),
        card("eye", R, "منع تصوير الشاشة", "لا تظهر نافذة بصمة في لقطات الشاشة أو عند مشاركتها ما دامت الخزنة مفتوحة."),
        card("check", G, "فحص السلامة", "يكشف أي ملف تلف أو عُدّل من خارج بصمة."),
        card("history", S, "تأخير المحاولات", "بعد 3 محاولات خاطئة، تزداد مدة الانتظار من 5 ثوانٍ حتى 15 دقيقة."))}
 <h2>النسخة الاحتياطية</h2>
 {steps('انقر «اختيار مكان» وحدد مجلداً على قرص آخر. تبقى النسخة مشفّرة.',
        'أبقِ القرص متصلاً ليُحدّثها بصمة، أو انقر «تحديث الآن».',
        'لفتحها لاحقاً، اقفل الخزنة وانقر «تحديد موقع الخزنة»، ثم اختر مجلد النسخة.')}
 <h2>إذا نسيت كلمة المرور</h2>
 {steps('انقر «نسيت كلمة المرور؟» وأدخل مفتاح الاسترداد.', 'عيّن كلمة مرور جديدة عندما يُطلب منك.')}
 {note("info", "shield", "لا تحمي الخزنة ملفاتها من برنامج ضار يعمل على الجهاز أثناء فتحها. اقفلها عند الانتهاء.")}
 """),
 ("globe", C, "الإنترنت والخصوصية", "مشكلات الاتصال والكاميرا وكلمات المرور", f"""
 <h2>فحص الإنترنت</h2>
 {steps('افتح «فحص الإنترنت» وانقر «بدء الفحص».',
        'راجع المسار من جهازك إلى الإنترنت. تظهر عبارة «المشكلة هنا» عند الجزء المتعطل.',
        'اتبع الخطوات المقترحة، ثم أعد الفحص.')}
 {table(["الجزء المتعطل", "ابدأ بـ"], [
   ["<b>جهازك</b>", "التحقق من الكابل أو Wi-Fi، ثم إعادة تشغيل محوّل الشبكة من الشاشة نفسها"],
   ["<b>الراوتر</b>", "الاقتراب منه، أو إعادة تشغيله"],
   ["<b>مزود الخدمة</b>", "التواصل معه إذا استمرت المشكلة بعد إعادة تشغيل الراوتر"],
   ["<b>بعض المواقع فقط</b>", "«مسح ذاكرة DNS» من الإصلاحات السريعة"]], "cmp")}
 {note("warn", "download", "قد يستهلك قياس السرعة حتى 200 م.ب. إذا كانت باقتك محدودة، فاختر «فحص دون قياس السرعة».")}
 <h2>الكاميرا والميكروفون</h2>
 <p>تعرض الشاشة البرامج التي استخدمتهما، ووقت الاستخدام ومدته، والبرنامج الذي يستخدمهما الآن.</p>
 {cards(card("bell", G, "إشعار البرامج الجديدة", "يصلك إشعار عند أول استخدام من برنامج جديد، ما دام بصمة يعمل."),
        card("shield", P, "فحص الملف", "يفحص برنامج سطح مكتب لا تعرفه بحثاً عن تهديدات."),
        card("settings", S, "إدارة الإذن", "تفتح إعدادات ويندوز. يمكن منع كل تطبيق من المتجر وحده، أما برامج سطح المكتب فتُمنع معاً."),
        card("eye", O, "حدود الشاشة", "قد لا يظهر برنامج يصل إلى الجهاز مباشرة دون المرور بويندوز."))}
 <h2>كلمات المرور المسرّبة</h2>
 <p>اكتب كلمة المرور وانقر «تحقق». إذا ظهرت في تسريب، فغيّرها في كل حساب يستخدمها. لا تُرسل الكلمة إلى الإنترنت، بل أول 5 خانات من بصمتها المشفّرة فقط.</p>
 """),
 ("conn", C, "مراقبة الشبكة", "البرامج المتصلة بالإنترنت والأجهزة على الراوتر", f"""
 <h2>مراقب الاتصالات</h2>
 <p>يعرض ما ينزّله كل برنامج وما يرفعه، والسرعة الحالية، ومن لا يحمل توقيعاً رقمياً. لبدء العدّ، انقر «بدء القياس» ووافق على طلب المسؤول.</p>
 {steps('افتح «مراقب الاتصالات» وابحث عن البرنامج.',
        'انقر «منع»، ثم وافق على طلب المسؤول. ينقطع البرنامج عن الإنترنت.',
        'للتراجع، انقر «السماح» في قائمة البرامج الممنوعة.')}
 {cards(card("windows", S, "برامج ويندوز", "لا يمكن منعها، لأن ذلك قد يقطع الإنترنت أو التحديثات."),
        card("refresh", O, "بعد تحديث البرنامج", "إذا تغيّر مساره، فلن يشمله المنع. تنبهك الشاشة لتمنعه من جديد."))}
 {note("info", "history", "يعدّ بصمة حجم البيانات دون قراءة محتواها. تشمل الأرقام مدة القياس فقط، ويتوقف القياس عند إغلاق بصمة.")}
 <h2>الأجهزة على الشبكة</h2>
 {steps('افتح «الأجهزة على الشبكة» وانقر «فحص الشبكة».',
        'راجع القائمة، وانقر «تسمية» لتمييز كل جهاز تعرفه.',
        'فعّل الإشعار ليصلك تنبيه عند انضمام جهاز جديد.')}
 {note("warn", "alert", "<b>إذا وجدت جهازاً لا تعرفه،</b> فغيّر كلمة مرور Wi-Fi من إعدادات الراوتر. استخدم الفحص على شبكتك فقط.")}
 <p>تغيّر بعض الهواتف عنوانها أحياناً، فتظهر كأنها أجهزة جديدة.</p>
 """),
 ("backup", O, "النسخ الاحتياطي", "نسخ المجلدات المهمة إلى قرص آخر واستعادتها", f"""
 <p class="lead">يحميك النسخ الاحتياطي من تعطل القرص والحذف بالخطأ وبرامج الفدية. الأفضل قرص خارجي تفصله بعد النسخ.</p>
 <h2>إعداد النسخ</h2>
 {steps('افتح «النسخ الاحتياطي» وأضف المجلدات التي لا تريد فقدانها.',
        'صِل قرصاً خارجياً وانقر «اختيار مكان»، ثم حدد مجلداً عليه.',
        'انقر «نسخ الآن». بعد المرة الأولى، تُنسخ الملفات الجديدة والمعدّلة فقط.')}
 {cards(card("refresh", G, "النسخ التلقائي", "يبدأ عند توصيل القرص ما دام بصمة يعمل، ويتكرر دورياً إذا بقي موصولاً."),
        card("history", S, "النسخ السابقة", "تبقى الملفات المعدّلة والمحذوفة 30 يوماً، ويمكن تغيير المدة من 7 أيام إلى سنة."))}
 {note("bad", "alert", "<b>إذا ظهر تنبيه «تغيّر كبير»،</b> فلا تتابع النسخ إلا إذا أجريت التغيير بنفسك. قد يكون السبب برنامج فدية، لذلك افحص جهازك أولاً.")}
 <h2>استعادة الملفات</h2>
 {steps('صِل قرص النسخ، وابحث عن اسم الملف في «استعادة ملف».',
        'اختر النسخة حسب تاريخها، ثم انقر «استعادة» وحدد مجلداً للحفظ.',
        'لاستعادة مجلد كامل، انقر «استعادة» بجانب اسمه.')}
 {note("info", "folder", "النسخة مجلد عادي غير مشفّر، ويمكن فتحها من أي جهاز دون بصمة. احفظ القرص في مكان آمن.")}
 """),
 ("finger", V, "قائمة الزر الأيمن", "استخدام بصمة مباشرة من مستكشف الملفات", f"""
 <div class="split"><div>
 <p class="lead">انقر أي ملف أو مجلد بالزر الأيمن، ثم اختر «بصمة». في ويندوز 11، تجدها ضمن «إظهار مزيد من الخيارات».</p>
 <p>يبدأ الفحص والتحليل والبحث فوراً. أما الضغط والتنظيم والحذف النهائي فتنتظر تأكيدك.</p>
 <p>يقبل خيارا الضغط والحذف النهائي حتى 15 عنصراً محدداً معاً.</p></div>
 <div class="menu"><div class="mh">{LOGO.replace('id="g"', 'id="gm"').replace("#g)", "#gm)")}<b>بصمة</b></div>
 {"".join(f'<div class="mi">{tile(n, h, "s")}{t}</div>' for n, h, t in [("shield", P, "فحص بحثاً عن تهديدات"), ("pie", O, "تحليل المساحة"), ("copy", C, "البحث عن الملفات المكررة"), ("organize", O, "تنظيم الملفات"), ("compress", O, "ضغط لتوفير المساحة"), ("shred", R, "حذف نهائي")])}</div></div>
 <h2>الخيارات حسب نوع العنصر</h2>
 {table(["الخيار", "الملفات", "الصور والفيديو", "المجلدات"], [[f"<b>{t}</b>"] + [f'<span class="ok">{ic("check")}</span>' if x else '<span class="no">–</span>' for x in m] for t, m in [
   ("فحص بحثاً عن تهديدات", (1, 1, 1)), ("حذف نهائي", (1, 1, 1)), ("ضغط لتوفير المساحة", (0, 1, 1)),
   ("تحليل المساحة", (0, 0, 1)), ("البحث عن الملفات المكررة", (0, 0, 1)), ("تنظيم الملفات", (0, 0, 1))]], "mx")}
 <h2>إظهار «بصمة» من أول نقرة في ويندوز 11</h2>
 {steps('افتح «الإعدادات» وفعّل «فتح القائمة الكاملة مباشرة».', 'أعد تشغيل مستكشف الملفات عندما يُطلب منك.')}
 {note("info", "settings", "يغيّر هذا الخيار قائمة الزر الأيمن لجميع الملفات، ويمكنك إيقافه في أي وقت.")}
 """),
 ("calendar", S, "المهام التلقائية والإعدادات", "وضع الألعاب والتنظيف المجدول والتقرير الأسبوعي", f"""
 <h2>وضع الألعاب</h2>
 <p>يهيئ الجهاز للعب، ثم يعيد كل شيء كما كان عند إيقافه.</p>
 {cards(card("x", R, "إغلاق برامج الخلفية", "يغلق البرامج التي تحددها فقط."),
        card("rocket", G, "رفع الأداء", "يفعّل خطة الطاقة الأعلى أداءً."),
        card("bell", O, "إيقاف الإشعارات", "يؤجل أيضاً التنظيف المجدول."), cols=3)}
 {note("warn", "alert", "احفظ عملك في البرامج المحددة قبل تفعيل وضع الألعاب.")}
 <h2>المهام المجدولة</h2>
 {table(["المهمة", "ماذا تفعل", "الموعد"], [
   [nm("calendar", S, "التنظيف المجدول"), "ينظّف العناصر التي تحددها. لا يشمل سلة المحذوفات ولا ملفات النظام", "يومي أو أسبوعي أو كل 4 أسابيع. متوقف افتراضياً"],
   [nm("bell", V, "التقرير الأسبوعي"), "يرسل إشعاراً يلخص حالة الجهاز خلال الأسبوع", "الجمعة 12:00 افتراضياً، ويمكن تغييره"]], "w3b")}
 <h2>إعدادات قد تحتاجها</h2>
 {cards(card("moon", V, "المظهر", "داكن أو فاتح أو حسب إعداد ويندوز."),
        card("folder", O, "المجلدات المستثناة", "مجلدات لا تريد أن يفحصها بصمة."),
        card("bell", C, "الإشعارات", "موعد التقرير الأسبوعي والتنبيهات الفورية."),
        card("history", S, "السجل", "استعادة ما نُقل إلى سلة المحذوفات أو مجلد المراجعة."))}
 """),
 ("wrench", R, "حل المشكلات", "المشكلات الشائعة وكيفية معالجتها", f"""
 {table(["المشكلة", "الحل"], [
   ["<b>حُذف ملف بالخطأ</b>", "افتح «السجل» وانقر «استعادة». لا ينطبق ذلك على الحذف النهائي ولا على الملفات المؤقتة."],
   ["<b>لا تظهر «بصمة» في قائمة الزر الأيمن</b>", "اضغط Shift مع الزر الأيمن، وتأكد من تفعيل القائمة في «الإعدادات»."],
   ["<b>السحب والإفلات لا يعمل</b>", "يمنعه ويندوز عندما يعمل بصمة كمسؤول. استخدم زر «اختيار ملفات» أو قائمة الزر الأيمن."],
   ["<b>لا تُفتح الخزنة بكلمة المرور</b>", "صِل الذاكرة التي تحتوي على ملف المفتاح إن فعّلته، أو استخدم مفتاح الاسترداد."],
   ["<b>بقي ملف من الخزنة مفتوحاً بعد قفلها</b>", "أغلق البرنامج الذي يستخدمه، ليحفظ بصمة التعديلات ويمحو النسخة المفتوحة."],
   ["<b>لا يستطيع برنامج الحفظ في «المستندات»</b>", "افتح «درع الفدية» وانقر «السماح له» إذا كنت تعرفه. ينطبق ذلك على بصمة أيضاً."],
   ["<b>لا يتصل برنامج بالإنترنت</b>", "افتح «مراقب الاتصالات» وتأكد من أنه ليس ضمن البرامج الممنوعة."],
   ["<b>لا تظهر الإشعارات</b>", "أوقف «عدم الإزعاج» في ويندوز، وتأكد من تشغيل بصمة في الخلفية."],
   ["<b>تعذّر حذف ملف لأنه مفتوح</b>", "أغلق البرنامج الذي يستخدمه، ثم أعد المحاولة."],
   ["<b>حدثت مشكلة بعد تغيير في النظام</b>", "افتح «نقاط الاستعادة» وارجع إلى نقطة سابقة للتغيير."]], "fix")}
 <h2>إذا استمرت المشكلة</h2>
 <p>أبلغ عنها في <a href="https://github.com/yosef-hassan/basma/issues">صفحة المشكلات</a> مع رقم الإصدار وصورة للشاشة.</p>
 {note("warn", "eye", "أخفِ أي معلومات شخصية في الصورة، لأن الصفحة عامة.")}
 <h2>إزالة بصمة</h2>
 <p>افتح إعدادات ويندوز، ثم «التطبيقات»، وأزل بصمة من القائمة. ستُسأل عن الاحتفاظ بالسجل والإعدادات.</p>
 """),
]

font = "".join(f'@font-face{{font-family:Plex;font-weight:{w};src:url("{(UI / "fonts" / f"IBMPlexSansArabic-{n}.ttf").as_uri()}")}}'
               for w, n in [(400, "Regular"), (500, "Medium"), (600, "SemiBold"), (700, "Bold")])
CSS = font + """
@page{size:210mm 297mm;margin:0}*{box-sizing:border-box;margin:0;padding:0}
html{-webkit-print-color-adjust:exact;print-color-adjust:exact}
body{font:400 10.6pt/1.75 Plex;color:#23273f;direction:rtl}
a{color:#5b36f2;font-weight:600;text-decoration:none}
.pg{width:210mm;height:297mm;position:relative;overflow:hidden;break-after:page;background:#fff}
.pg:last-child{break-after:auto}
svg.i{width:20px;height:20px;stroke:currentColor;fill:none;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round;flex:none}
.hd{background:#0b0d19;color:#fff;height:43mm;padding:0 17mm;display:flex;align-items:center;gap:6mm;position:relative}
.hd::after,.bar{content:"";position:absolute;bottom:0;left:0;right:0;height:1.3mm;background:linear-gradient(270deg,#7c5cff,#22d3ee)}
.hd h1{font-size:23pt;line-height:1.35;font-weight:700}.hd p{color:#b4b9d8;font-size:11pt}
.hd .n{margin-right:auto;font-size:40pt;font-weight:700;color:#2c3153;line-height:1}
.bd{padding:8mm 17mm 0}
.ft{position:absolute;bottom:0;left:17mm;right:17mm;height:14mm;border-top:1px solid #e3e5f1;display:flex;align-items:center;gap:7px;font-size:9pt;color:#5c6186}
.ft svg{width:18px;height:18px}.ft b{color:#23273f}.ft .p{margin-right:auto;font-weight:700;color:#5b36f2;font-size:10.5pt}
.t{width:42px;height:42px;border-radius:12px;display:grid;place-items:center;flex:none;color:#fff;background:var(--h)}
.t.s{width:27px;height:27px;border-radius:8px}.t.s svg.i{width:15px;height:15px}
.t.xl{width:66px;height:66px;border-radius:18px}.t.xl svg.i{width:33px;height:33px}
h2{font-size:14.5pt;font-weight:700;color:#0a0c1f;margin:6.5mm 0 2.5mm;line-height:1.4}.bd>h2:first-child{margin-top:0}
p{margin-bottom:2mm}.lead{font-size:12pt;font-weight:500;color:#0a0c1f;margin-bottom:4mm}
.cards{display:grid;gap:3.5mm;margin:0 0 3mm}.c2{grid-template-columns:1fr 1fr}.c3{grid-template-columns:repeat(3,1fr)}
.card{background:#f5f6fc;border:1px solid #e3e5f1;border-radius:14px;padding:4mm;display:flex;gap:3.5mm}
.c3 .card{display:block}.c3 .t{margin-bottom:2.5mm}
.card b{font-size:11.5pt;color:#0a0c1f}.card p{font-size:10pt;line-height:1.7;margin:0}
.steps{list-style:none;counter-reset:s;margin:0 0 3mm}
.steps li{counter-increment:s;display:flex;gap:3.5mm;position:relative;padding-bottom:2.6mm}
.steps li::before{content:counter(s);width:26px;height:26px;border-radius:9px;background:#5b36f2;color:#fff;font-weight:700;font-size:10.5pt;display:grid;place-items:center;flex:none;line-height:1;position:relative;z-index:1}
.steps li:not(:last-child)::after{content:"";position:absolute;right:12px;top:26px;bottom:0;width:2px;background:#ded8fb}
.steps li>div{padding-top:1px}
.note{display:flex;gap:3mm;padding:3mm 4mm;border-radius:12px;margin:3mm 0;font-size:10.2pt;line-height:1.7}
.note svg{margin-top:3px}.note.info{background:#e8f7fb;color:#0c4a5a}.note.warn{background:#fff4e0;color:#6b4300}.note.bad{background:#fdeaee;color:#8d1a30}
table{width:100%;border-collapse:separate;border-spacing:0;border:1px solid #e0e2ef;border-radius:13px;overflow:hidden;font-size:10pt;line-height:1.6;margin:0 0 3mm}
table{background:#14172a}th{color:#fff;font-weight:600;text-align:right;padding:2.3mm 4mm}
td{background:#fff;padding:2.1mm 4mm;border-top:1px solid #e9ebf5;vertical-align:middle}tbody tr:nth-child(even) td{background:#f8f9fd}td b{color:#0a0c1f}
.nm{display:flex;align-items:center;gap:2.5mm;white-space:nowrap}
.tag{display:inline-block;padding:0 10px;border-radius:99px;font-weight:600;font-size:9.3pt;white-space:nowrap}
.tag.good{background:#dcf5eb;color:#076a48}.tag.bad{background:#fde3e8;color:#a81d36}.tag.warn{background:#ffedcc;color:#7a4b00}
.mx th:not(:first-child),.mx td:not(:first-child){text-align:center}.ok{color:#0a8a5f;display:inline-grid;vertical-align:middle}.ok svg.i{stroke-width:3}.no{color:#a4a8c2}
.fix td:first-child{width:36%}.fix td{padding:2.1mm 4mm}.nav td{padding:2.8mm 4mm}.cmp td:first-child{width:22%}.w3b td:last-child{width:32%}
.split{display:grid;grid-template-columns:1fr 66mm;gap:9mm;align-items:center}
.menu{background:#11131f;color:#eef0ff;border-radius:14px;padding:3mm;font-size:10pt;font-weight:500}
.mh{display:flex;align-items:center;gap:8px;padding:1mm 2mm 2.5mm;border-bottom:1px solid #2b2f4a;margin-bottom:1.5mm;font-size:11.5pt}.mh svg{width:24px;height:24px}
.mi{display:flex;align-items:center;gap:9px;padding:1.3mm 2mm}
.cover{background:#07080f;color:#fff;display:flex;flex-direction:column;align-items:center;text-align:center}
.cover .bg,.cover .big{position:absolute}.cover .bg{inset:0;background:radial-gradient(130mm 100mm at 90% 0%,#2a2065,#07080f00),radial-gradient(130mm 100mm at 5% 100%,#0b4556,#07080f00)}
.cover>*:not(.bg):not(.bar):not(.cf){position:relative}
.cover .lg{margin-top:62mm}.cover .lg svg{width:58mm;height:58mm;display:block}
.cover h1{font-size:58pt;line-height:1.3;font-weight:700;margin-top:3mm}
.cover .tg{font-size:17pt;font-weight:500;color:#9be9f7}
.cover .ti{margin-top:21mm;font-size:22pt;font-weight:600}.cover .ds{font-size:12.5pt;color:#b9bedc;margin-top:1mm}
.cover .cf{position:absolute;bottom:17mm;left:0;right:0;font-size:11pt;color:#b9bedc}
.cover .bar{height:2.2mm}
.toc a{display:flex;align-items:center;gap:5mm;padding:1.6mm 1mm;border-bottom:1px solid #e6e8f3;color:#23273f;font-weight:400}
.toc b{display:block;font-size:12pt;color:#0a0c1f;line-height:1.45}.toc small{display:block;line-height:1.5;font-size:9.6pt;color:#4a4f74}.toc .pn{margin-right:auto;font-size:15pt;font-weight:700;color:#5b36f2}
"""


def page(i, n, h, title, sub, body, pid, num=""):
    return (f'<section class="pg" id="{pid}"><header class="hd">{tile(n, h, "xl")}<div><h1>{title}</h1><p>{sub}</p></div>'
            f'<span class="n">{num}</span></header><div class="bd">{body}</div>'
            f'<footer class="ft">{LOGO.replace(chr(34) + "g" + chr(34), chr(34) + "f" + str(i) + chr(34)).replace("#g)", f"#f{i})")}'
            f'<b>بصمة</b><span>دليل الاستخدام</span><span class="p">{i}</span></footer></section>')


cover = (f'<section class="pg cover"><div class="bg"></div><div class="lg">{LOGO}</div><h1>بصمة</h1>'
         f'<div class="tg">درعك الذكي.. ببصمتك</div><div class="ti">دليل الاستخدام</div>'
         f'<div class="ds">صحة الجهاز وتنظيفه وأمانه من نافذة واحدة</div><div class="cf">الإصدار {VERSION}</div><div class="bar"></div></section>')
toc = '<div class="toc">' + "".join(
    f'<a href="#s{k}">{tile(n, h)}<span><b>{t}</b><small>{s}</small></span><span class="pn">{k + 2}</span></a>'
    for k, (n, h, t, s, _) in enumerate(PAGES, 1)) + "</div>"
html = (f'<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8"><title>دليل استخدام بصمة</title><style>{CSS}</style><body>'
        + cover + page(2, "docs", V, "المحتويات", "انقر أي قسم للانتقال إليه", toc, "toc")
        + "".join(page(k + 2, *p, f"s{k}", k) for k, p in enumerate(PAGES, 1)))

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    f = pathlib.Path(tmp) / "guide.html"
    f.write_text(html, "utf-8")
    subprocess.run([EDGE, "--headless", "--disable-gpu", f"--user-data-dir={tmp}/profile", "--no-pdf-header-footer",
                    "--allow-file-access-from-files", f"--print-to-pdf={OUT}", f.as_uri()],
                   check=True, capture_output=True, timeout=90)
print(OUT.stat().st_size)
